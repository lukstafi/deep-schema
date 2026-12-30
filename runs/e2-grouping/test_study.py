"""Exact fixtures only. No learner jobs, and output files only in a temporary directory."""
import contextlib
import copy
import hashlib
import io
import json
from math import log
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import check
import study as s


def part(true, missed=(), extra=()):
    return dict(true=true, missed=[list(p) for p in missed], short=0,
                extra=[list(p) for p in extra], weakest=9., strongest=1.)


def result(**rules):
    """One count, from (missed, extra) of each rule at waits 32 and 64."""
    return dict(waits={str(w): {name: dict(convention=part(16), sticking=part(8, *pulls[i]))
                                for name, pulls in rules.items()} for i, w in enumerate((32, 64))})


class Study(unittest.TestCase):
    def test_seeds(self):
        good = [s.settings["choose"], s.report, s.count]
        s.check_seeds(*good)
        for i, bad in ((0, [20081, 20032, 20033]), (1, {**s.report, 16: s.report[64]}),
                       (1, {64: s.report[64]}), (2, {256: s.settings["choose"]})):
            with self.assertRaisesRegex(ValueError, "MISMATCH seed", msg="MISMATCH seeds"):
                s.check_seeds(*good[:i], bad, *good[i+1:])

    def test_choice(self):
        one, none = [(0, 1)], []
        # One wrong pull counts the same whether missed or added. Half the wait breaks the tie.
        found = {(16, 1): result(a=[(one, none), (none, none)], b=[(none, none), (one, one)],
                                 c=[(none, none), (none, one)]),
                 (64, 1): result(a=[(none, none)]*2, b=[(none, none)]*2, c=[(none, none)]*2)}
        choice = s.best(found, ["a", "b", "c"], [32, 64])
        self.assertEqual(choice["winner"], "c", "MISMATCH choice")
        self.assertEqual(choice["scores"]["b"], [0, 2/24], "MISMATCH score")
        self.assertEqual(s.best(found, ["b", "c"], [32])["winner"], "b", "MISMATCH grid order")

    def test_sizes_weigh_the_same(self):
        found = {(16, 1): result(a=[([(0, 1)], [])]*2), (64, 1): result(a=[([], [])]*2),
                 (64, 2): result(a=[([], [])]*2)}
        self.assertEqual(s.score(found, "a", 32), s.Fraction(1, 24), "MISMATCH weight")

    def test_arms(self):
        self.assertEqual(s.arms("evidence:0.01:A/4"), dict(
            old="change:0.2:16", window="change:0.2:A/4", evidence="evidence:0.01:16",
            new="evidence:0.01:A/4"), "MISMATCH arms")

    def test_masks(self):
        data = bytes(65536*16)
        count = result(new=[([(0, 1)], [(0, 5)]), ([], [])])
        count["prefix_digest"] = hashlib.md5(bytes(2*(65536//2 + 1))).hexdigest()
        runs = dict(new=dict(items=[dict(host=0, true=[0, 1], selected=[0, 5])]))
        s.same_masks(16, data, count, dict(new="new"), runs)
        for selected in ([0, 1, 5], [0], [0, 1]):
            bad = copy.deepcopy(runs)
            bad["new"]["items"][0]["selected"] = selected
            with self.assertRaisesRegex(ValueError, "MISMATCH new mask", msg="MISMATCH mask"):
                s.same_masks(16, data, count, dict(new="new"), bad)
        with self.assertRaisesRegex(ValueError, "MISMATCH prefix", msg="MISMATCH digest"):
            s.same_masks(16, b"\1" + data, count, dict(new="new"), runs)

    def test_verdict(self):
        good = [dict(drawers=n, arm="new", failed=0, D=0.006, below=6, arrivals=6, seeds=10) for n in (16, 64)]
        self.assertTrue(s.verdicts(good)["both"], "MISMATCH verdict")
        self.assertFalse(s.verdicts(good[:1])["both"], "MISMATCH one size")
        for change in (dict(D=0.0066), dict(below=5), dict(arrivals=5), dict(failed=1)):
            self.assertFalse(s.verdicts([good[0], {**good[1], **change}])["both"], "MISMATCH verdict")


class Check(unittest.TestCase):
    def test_window(self):
        # Host 0, action 1 pulled at time 0 with outcome 1, then action 2 until the label.
        for back, count in ((4, 1), (5, 0)):
            pairs = [3] + [4]*(back-1) + [1]
            outcomes, after = check.watch(pairs, {0}, 4)
            self.assertEqual((outcomes[0], len(after[0, 3]), len(after[0, 4])), ([1], count, 1), "MISMATCH window")

    def test_latest(self):
        _, after = check.watch([2, 3, 2, 0], {0}, 16)
        self.assertEqual((after[0, 2], after[0, 3]), ([0], []), "MISMATCH latest")

    def test_judge(self):
        # Opposite signs in 40 of 100 labels give 40 log 2, on either side of the cutoff.
        outcomes = [0, 1]*50
        def chosen(level, m=20):
            return check.judge(f"evidence:{level}:16", 32, outcomes, [0]*m, [1]*m)
        self.assertAlmostEqual(chosen(1)[1], 40*log(2), msg="MISMATCH evidence")
        edge = 32/2**40
        self.assertEqual([chosen(edge*f)[0] for f in (0.99, 1.01)], [False, True], "MISMATCH cutoff")
        self.assertEqual([check.judge("change:0.2:16", 32, outcomes, [0]*m, [1]*m)[0] for m in (23, 24)],
                         [False, True], "MISMATCH support")

    def test_causes(self):
        rows = check.causes(16)
        self.assertEqual([(k, p[0], len(p)) for k, p in rows],
                         [("convention", 0, 8), ("convention", 8, 8)]
                         + [("sticking", a, 2) for a in (16, 18, 20, 22)], "MISMATCH causes")

    def test_inventory(self):
        jobs = check.inventory()
        self.assertEqual((len(jobs), jobs["256-20131"][1:4]), (25, ["256", "20131", "32"]), "MISMATCH inventory")
        self.assertEqual(jobs["16-20091"][4:], ["change:0.2:16", "change:0.2:A/8", "evidence:0.001:16",
                                                "evidence:0.001:A/8"], "MISMATCH rules")
        with self.assertRaisesRegex(ValueError, "MISMATCH .* command", msg="MISMATCH missing rule"):
            check.recount(("16-20091", jobs["16-20091"][:-1]))

    def test_compare(self):
        found = dict(sticking=part(8, [(0, 1)]))
        check.compare("a", found, copy.deepcopy(found))
        for field, value in (("missed", []), ("extra", [[0, 2]]), ("weakest", 9.1), ("true", 7)):
            bad = copy.deepcopy(found)
            bad["sticking"][field] = value
            with self.assertRaisesRegex(ValueError, f"MISMATCH a sticking {field}", msg="MISMATCH "+field):
                check.compare("a", found, bad)


class Explain(unittest.TestCase):
    def judged(self, *edits):
        """The lines on a rerun that differs from a small result by (place, new value) edits."""
        old = dict(T=4000, selection=.25, items=[dict(host=5, born=7000, largest=1), dict(host=9, born=8000, largest=1)],
                   blocks=[[1000, .125, [[5, 7000, 40, .5]]], [2000, .0625, []]],
                   growth=dict(asked=2, events=[[7000, 5, 0, .75, None], [8000, 9, 1, -3e14, None]],
                               remaining=[[3, 512, -3e14], [4, 512, -.5], [6, 100, None]]))
        new = copy.deepcopy(old)
        for (*path, last), value in edits:
            part = new
            for key in path:
                part = part[key]
            part[last] = value
        return list(check.explain(old, new))

    def test_rounded(self):
        # A fraction may round to a whole number, which prints without a point.
        self.assertEqual(self.judged((("selection",), .25*(1 + 2**-40)), (("items", 1, "largest"), 1 - 2**-50)), [
            "rounded numbers that differ: 2, at most by 9.1e-13 of the recorded size, at selection 0.25 -> 0.2500000000002274",
            "other changes: 0", "ROUNDING ONLY"], "MISMATCH a rounded number")
        # Fractions that print without a point. In a grid the later rows are still compared.
        for old, new, size, where in (
                (dict(grid=[[2000, 2200202486057581], [4000, .5]]), dict(grid=[[2000, 2200202486057919], [4000, .5*(1 + 2**-40)]]),
                 "2, at most by 9.1e-13", "grid[1][1] 0.5 -> 0.5000000000004547"),
                (dict(blocks=[dict(sticking=dict(idle=dict(variance=4800735825679556)))]),
                 dict(blocks=[dict(sticking=dict(idle=dict(variance=4800735825679557)))]),
                 "1, at most by 2.1e-16", "blocks[0].sticking.idle.variance 4800735825679556 -> 4800735825679557")):
            self.assertEqual(list(check.explain(old, new)), [
                f"rounded numbers that differ: {size} of the recorded size, at {where}", "other changes: 0", "ROUNDING ONLY"],
                "MISMATCH a whole fraction passed for a count")
        far = self.judged((("blocks", 1, 1), .0626))
        self.assertIn("by 0.0016 of the recorded size, at blocks[1][1] 0.0625 -> 0.0626", far[0], "MISMATCH size of a change")
        self.assertRegex(far[-1], "^ONLY ROUNDED NUMBERS CHANGED, but by more than 1e-08", "MISMATCH a large change passed for rounding")

    def test_other(self):
        for kind, path, value, shown in (
                ("count", ("growth", "asked"), 3, "growth.asked 2 -> 3"),
                ("count of a call", ("blocks", 0, 2, 0, 2), 41, "blocks[0][2][0] [5, 7000, 40] -> [5, 7000, 41]"),
                ("event", ("growth", "events", 0, 1), 6, "growth.events[0] [7000, 5, 0] -> [7000, 6, 0]"),
                ("missing event", ("growth", "events"), [[7000, 5, 0, .75, None]], "growth.events.length 2 -> 1"),
                ("order", ("items",), [dict(host=9, born=8000, largest=1), dict(host=5, born=7000, largest=1)], "items[0] [5] -> [9]"),
                ("missing value", ("growth", "events", 0, 3), None, "growth.events[0][3] 0.75 -> None"),
                ("new value", ("growth", "remaining", 2, 2), .5, "growth.remaining[2][2] None -> 0.5"),
                ("arrival", ("T",), 4001, "T 4000 -> 4001"),
                ("arrival of an item", ("items", 0, "born"), 7001, "items[0].born 7000 -> 7001"),
                ("field", ("extra",), .5, "fields [] -> ['extra']")):
            lines = self.judged((path, value), (("selection",), .25*(1 + 2**-40)))
            self.assertRegex(lines[0], "^rounded numbers that differ: 1, ", f"MISMATCH numbers beside a changed {kind}")
            self.assertEqual(lines[1:], [f"other changes: 1, first {shown}", "MORE THAN ROUNDED NUMBERS CHANGED"], f"MISMATCH a changed {kind}")

    def test_places(self):
        """Every number that a replayed record prints with a point is at a place listed for fractions."""
        def points(value, place):
            if isinstance(value, (dict, list)):
                for k, v in value.items() if isinstance(value, dict) else enumerate(value):
                    yield from points(v, (*place, k))
            elif type(value) is float:
                yield check.name(place)

        timed = {"processor_seconds", "steps_per_second"}
        for study in ("e2-recovery", "e2-climb", "e2-grouping", "e2-reach", "e2-found", "e2-heads"):
            found = set()
            for path in Path("runs", study).glob("**/stream.json"):
                for arm in set(path.parent.glob("*.json")) - {path, path.parent / "count.json"}:
                    found.update(points(json.loads(arm.read_text())["result"], ()))
            self.assertTrue(found, f"MISMATCH no records of {study}")
            self.assertEqual({p for p in found if not check.fractions.fullmatch(p)}, timed, f"MISMATCH places of {study}")

    def test_pairs(self):
        # The score at the same place belongs to another event, so its distance says nothing.
        lines = self.judged((("growth", "events", 0), [6000, 8, 0, .1, None]), (("growth", "events", 1, 3), .2))
        self.assertEqual(lines[:2], ["rounded numbers that differ: 0", "other changes: 1, first growth.events[0] [7000, 5, 0] -> [6000, 8, 0]"],
                         "MISMATCH scores of different events were paired")

    def test_apart(self):
        for moved in (-3e14*(1 + 7e-9), -300000002100001):
            self.assertEqual(self.judged((("growth", "remaining", 0, 2), moved)), [
                "rounded numbers that differ: 0",
                f"set apart, shares of unchosen candidates below -1 in both runs: 1, growth.remaining[0][2] -300000000000000.0 -> {moved} (by 7e-09)",
                "other changes: 0", "ROUNDING ONLY, besides the numbers set apart"], "MISMATCH a share set apart")
        # Neither the share of a chosen candidate nor one that crosses -1 is set apart.
        for path, value in ((("growth", "events", 1, 3), -3.1e14), (("growth", "remaining", 0, 2), -.5), (("growth", "remaining", 1, 2), -2.)):
            lines = self.judged((path, value))
            self.assertEqual(len(lines), 3, "MISMATCH a share wrongly set apart")
            self.assertRegex(lines[-1], "^ONLY ROUNDED NUMBERS CHANGED, but", "MISMATCH a share passed for rounding")


class Replay(unittest.TestCase):
    def test_piece(self):
        first = {"e2-recovery": {20031, 20051}, "e2-climb": {20031, 20061, 20071}, "e2-grouping": {20031, 20081, 20091},
                 "e2-reach": {20031}, "e2-found": {20031, 20141, 20151}, "e2-heads": {20031, 20161, 20171}}
        for study, expected in first.items():
            commands = {}
            for path in Path("runs", study).glob("**/stream.json"):
                stream = json.loads(path.read_text())
                commands[path] = stream.get("result", stream)["command"]
            self.assertEqual(check.piece(commands, True, None), expected, f"MISMATCH quick piece of {study}")
            self.assertEqual(check.piece(commands, False, None), {int(c[4]) for c in commands.values()}, f"MISMATCH whole {study}")
            self.assertEqual(check.piece(commands, False, [20031]), {20031}, f"MISMATCH chosen seed of {study}")
            with self.assertRaisesRegex(ValueError, "MISMATCH no record", msg="MISMATCH accepted an unknown seed"):
                check.piece(commands, False, [20031, 1])

    def test_arguments(self):
        piece = "choose a piece of a --replay"
        for words, reason in ((["--quick"], piece), (["--seeds", "20031"], piece),
                              (["--replay", "e2-heads", "--quick", "--seeds", "20031"], "not allowed with"),
                              (["--replay", "e2-heads", "--seeds"], "expected at least one"), (["--replay", "e3"], "invalid choice")):
            text = io.StringIO()
            # Neither the count checker nor a replay may start.
            with (mock.patch.object(check, "inventory", side_effect=AssertionError(f"MISMATCH accepted {words}")),
                  mock.patch.object(check, "replay", side_effect=AssertionError(f"MISMATCH accepted {words}")),
                  contextlib.redirect_stderr(text), self.assertRaises(SystemExit, msg=f"MISMATCH accepted {words}") as refusal):
                check.main(words)
            self.assertEqual(refusal.exception.code, 2, f"MISMATCH status of {words}")
            self.assertIn(reason, text.getvalue(), f"MISMATCH reason for {words}")
        for words, asked in (([], (False, None)), (["--quick"], (True, None)), (["--seeds", "20031", "20161"], (False, [20031, 20161]))):
            with mock.patch.object(check, "replay") as replay:
                check.main(["--replay", "e2-heads", *words])
            self.assertEqual(replay.call_args_list, [mock.call("e2-heads", *asked)], f"MISMATCH meaning of {words}")

    def test_replay(self):
        # Three seeds with 1, 2 and 3 arms. The stand-in learner prints its own arguments.
        whole, exe, lines, pin = s.e2["checksum"], check.programs[0], [], float(s.climb.pins[16])
        grid = [[1000, 2*pin], [2000, pin*(1 - 2**-40)], [4000, pin/2]]

        def output(command, input=None):
            return b"pairs" if input is None else json.dumps(dict(words=command[1:], processor_seconds=1, failed=None, grid=grid)).encode()

        def replay(*args):
            text = io.StringIO()
            with contextlib.redirect_stdout(text):
                try:
                    check.replay("e2-heads", *args)
                    failed = None
                except ValueError as error:
                    failed = str(error)
            lines[:] = text.getvalue().splitlines()
            return {line.split()[0] for line in lines[:-1]}, lines[-1], failed

        self.addCleanup(os.chdir, os.getcwd())
        with (tempfile.TemporaryDirectory() as folder,
              mock.patch.object(check.runpy, "run_path", return_value=dict(checksum=whole, arrival=s.climb.arrival)),
              mock.patch.object(check.subprocess, "check_output", output)):
            os.chdir(folder)
            for seed in (1, 2, 3):
                own = Path("runs/e2-heads/report", f"16-{seed}")
                own.mkdir(parents=True)
                stream = dict(command=[exe, "--generate", "16", "4", str(seed), "9"], sha256=hashlib.sha256(b"pairs").hexdigest())
                (own / "stream.json").write_text(json.dumps(dict(result=stream)))
                (own / "count.json").write_text("{}")
                for arm in range(seed):
                    result = dict(words=[str(seed), str(arm)], processor_seconds=2, failed=None, grid=grid)
                    record = dict(command=[exe, str(seed), str(arm)], checksum=whole(result), result=result)
                    (own / f"{arm}.json").write_text(json.dumps(record))
            every, last, failed = replay()
            self.assertEqual((len(every), last, failed), (6, "6 of 6 recorded arms of e2-heads repeat, 0 differ, 0 skipped", None),
                             "MISMATCH whole replay")
            quick, last, failed = replay(True)
            self.assertEqual((last, failed), ("1 of 6 recorded arms of e2-heads repeat, 0 differ, 5 skipped on seeds 2 3", None),
                             "MISMATCH quick replay")
            rest, last, failed = replay(False, [2, 3])
            self.assertEqual((last, failed), ("5 of 6 recorded arms of e2-heads repeat, 0 differ, 1 skipped on seeds 1", None),
                             "MISMATCH chosen seeds")
            self.assertEqual((quick | rest, quick & rest), (every, set()), "MISMATCH pieces do not add up")
            path = Path("runs/e2-heads/report/16-3/1.json")
            record = json.loads(path.read_text())
            # The studies read an arrival off the grid. A last digit can move it.
            crossed = copy.deepcopy(record)
            crossed["result"]["grid"][1][1] = pin*(1 + 2**-40)
            path.write_text(json.dumps(dict(crossed, checksum=whole(crossed["result"]))))
            replay(False, [3])
            at = lines.index(f"{path} 1 False")
            self.assertRegex(lines[at+1], "^  rounded numbers that differ: 1, at most by 1.8e-12 of", "MISMATCH a crossed threshold's size")
            self.assertEqual(lines[at+2:at+4], ["  other changes: 1, first arrival 4000 -> 2000", "  MORE THAN ROUNDED NUMBERS CHANGED"],
                             "MISMATCH an arrival moved by rounding")
            record["result"]["words"] = ["other"]
            path.write_text(json.dumps(dict(record, checksum=whole(record["result"]))))
            _, last, failed = replay(False, [3])
            self.assertEqual((last, failed), ("2 of 6 recorded arms of e2-heads repeat, 1 differ, 3 skipped on seeds 1 2",
                                              f"MISMATCH replay {path}"), "MISMATCH a changed record")
            # The times differ too, and are left out.
            at = lines.index(f"{path} 1 False")
            self.assertEqual(lines[at+1:at+4], ["  rounded numbers that differ: 0", "  other changes: 2, first words.length 1 -> 2, words[0] other -> 3",
                                                "  MORE THAN ROUNDED NUMBERS CHANGED"], "MISMATCH explanation of a changed record")


if __name__ == "__main__":
    unittest.main()
