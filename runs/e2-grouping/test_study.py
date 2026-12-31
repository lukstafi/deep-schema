"""Exact fixtures only. No learner jobs, and output files only in a temporary directory."""
import contextlib
import copy
import hashlib
import io
import json
from math import log
import os
from pathlib import Path
import random
import re
import struct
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
        counts = {str(path.parent.relative_to(check.root)) for path in check.root.glob("**/count.json")}
        self.assertEqual((len(counts), set(jobs)), (31, counts), "MISMATCH a count that nothing checks")
        self.assertEqual(jobs["report/256-20131"][1:4], ["256", "20131", "32"], "MISMATCH inventory")
        self.assertEqual(jobs["choose/64-20031"][1:], ["64", "20031", "32,64,128", *s.grid], "MISMATCH inventory of the choice")
        self.assertEqual(jobs["report/16-20091"][4:], ["change:0.2:16", "change:0.2:A/8", "evidence:0.001:16",
                                                "evidence:0.001:A/8"], "MISMATCH rules")
        with self.assertRaisesRegex(ValueError, "MISMATCH .* command", msg="MISMATCH missing rule"):
            check.recount(("report/16-20091", jobs["report/16-20091"][:-1]))

    def test_recount(self):
        """A count of the choice at two waits on a made-up stream. Its digest covers the longer one."""
        rules, stream = ["change:0.2:16", "evidence:0.1:A/4"], random.Random(1)
        pairs = [stream.randrange(64) for _ in range(65536*16//32 + 1)]
        data = struct.pack(f"<{len(pairs)}H", *pairs)
        command = ["count", "16", "7", "32,64", *rules]
        counted = {str(wait): {rule: check.rebuild(pairs[:65536*16//wait + 1], 16, rule) for rule in rules} for wait in (64, 32)}
        good = dict(command=command, result=dict(prefix_digest=hashlib.md5(data).hexdigest(), waits=counted))
        made = {("count", "--pairs", "16", "7", "32"): data}
        with (tempfile.TemporaryDirectory() as folder, mock.patch.object(check, "root", Path(folder)),
              mock.patch.object(check.subprocess, "check_output", lambda own: made[tuple(own)])):
            path = Path(folder) / "choose/16-7/count.json"
            path.parent.mkdir(parents=True)

            def recount(change=lambda r: None):
                record = copy.deepcopy(good)
                change(record["result"])
                path.write_text(json.dumps(record))
                return check.recount(("choose/16-7", command))
            self.assertEqual(recount(), "choose/16-7", "MISMATCH a count that agrees")
            for says, change in (("stream", lambda r: r.update(prefix_digest=hashlib.md5(data[:65536*16//64*2 + 2]).hexdigest())),
                                 ("change:0.2:16 sticking true", lambda r: r["waits"]["64"][rules[0]]["sticking"].update(true=7)),
                                 ("command", lambda r: r["waits"].pop("64"))):
                with self.assertRaisesRegex(ValueError, f"MISMATCH .*{says}$", msg=f"MISMATCH accepted another {says}"):
                    recount(change)
            # A program that stops early, and counted no more than that itself.
            made.update({key: data[:-2] for key in made})
            with self.assertRaisesRegex(ValueError, "MISMATCH .*stream$", msg="MISMATCH accepted a short stream"):
                recount(lambda r: r.update(prefix_digest=hashlib.md5(data[:-2]).hexdigest()))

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
                (dict(before=dict(blocks=[[1000, 2200202486057581]])), dict(before=dict(blocks=[[1000, 2200202486057919]])),
                 "1, at most by 1.5e-13", "before.blocks[0][1] 2200202486057581 -> 2200202486057919"),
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
        found = set()
        for path in Path("runs/e1-startup").glob("*/*.json"):
            found.update(p for arm in json.loads(path.read_text())["arms"].values() for p in points(arm, ()))
        self.assertTrue(found, "MISMATCH no records of e1-startup")
        self.assertEqual({p for p in found if not check.fractions.fullmatch(p)}, set(), "MISMATCH places of e1-startup")
        for study in check.studies[:-1]:
            found = set()
            for path in Path("runs", study).glob("**/stream.json"):
                for arm in set(path.parent.glob("*.json")) - {path, path.parent / "count.json"}:
                    found.update(points(json.loads(arm.read_text())["result"], ()))
            self.assertTrue(found, f"MISMATCH no records of {study}")
            self.assertEqual({p for p in found if not check.fractions.fullmatch(p)}, timed | {f"before.{p}" for p in timed if f"before.{p}" in found},
                             f"MISMATCH places of {study}")

    def test_chains(self):
        """An arm of e1-startup, where a creation is known by its step and history."""
        old = dict(T=4000, whole=dict(wrong=0), blocks=dict(host=[.25, 1]), events=[dict(at=2000, path="r", support=512, share=.75, head_error=1)],
                   candidates=[dict(path="u", support=512, share=-3e14, head_error=.5)])
        def lines(change):
            new = copy.deepcopy(old)
            change(new)
            return list(check.explain(old, new))
        for change, place in ((lambda r: r["whole"].update(wrong=1e-5), "whole.wrong"), (lambda r: r["blocks"]["host"].__setitem__(1, 1 - 2**-50), "blocks.host[1]"),
                              (lambda r: r["events"][0].update(share=.76), "events[0].share"), (lambda r: r["events"][0].update(head_error=1.1), "events[0].head_error")):
            out = lines(change)
            self.assertRegex(out[0], f"^rounded numbers that differ: 1, .* at {re.escape(place)} ", f"MISMATCH {place} taken for a count")
            self.assertEqual(out[1], "other changes: 0", f"MISMATCH {place}")
        for change, shown in ((lambda r: r["events"][0].update(at=3000, share=.1), "events[0] [2000, 'r'] -> [3000, 'r']"),
                              (lambda r: r["events"][0].update(path="l"), "events[0] [2000, 'r'] -> [2000, 'l']"),
                              (lambda r: r["events"][0].update(support=511), "events[0].support 512 -> 511"), (lambda r: r.update(T=5000), "T 4000 -> 5000")):
            self.assertEqual(lines(change), ["rounded numbers that differ: 0", f"other changes: 1, first {shown}", "MORE THAN ROUNDED NUMBERS CHANGED"],
                             "MISMATCH a changed creation")
        self.assertRegex(lines(lambda r: r["candidates"][0].update(share=-2e14))[1], "^set apart, .*: 1, candidates", "MISMATCH a share set apart")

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


# A study in a temporary folder has no commit, so its records stand on the disk.
disk = dict(head=lambda: "commit", committed=lambda study, commit: {p: p for p in sorted(Path("runs", study).glob("*/**/*.json"))},
            contents=lambda files: ((p, p.read_bytes()) for p in files))


class Replay(unittest.TestCase):
    def test_piece(self):
        first = {"e2-recovery": {20031, 20051}, "e2-climb": {20031, 20061, 20071}, "e2-grouping": {20031, 20081, 20091},
                 "e2-reach": {20031}, "e2-found": {20031, 20141, 20151}, "e2-heads": {20031, 20161, 20171},
                 "e2-clock": {20031, 20181, 20191}, "e2/confirmation": {20101}, "e1-startup": {31, 101},
                 "e2-supplied": {20031, 20041}, "e2-fresh": {20031, 20201}, "e2-copies": {20031, 20231}, "e2-change": {20031, 20241}}
        self.assertEqual(set(first), set(check.studies), "MISMATCH studies")
        for study, expected in first.items():
            # No learner runs. What a piece would rerun is read off the seeds it reaches.
            whole, real = [], check.piece

            def piece(streams, quick, seeds):
                whole.append({seed for _, seed in streams})
                chosen.append(real(streams, quick, seeds))
                raise InterruptedError

            for quick, seeds, want in ((True, None, expected), (False, None, None), (False, [min(expected)], {min(expected)})):
                chosen = []
                with mock.patch.object(check, "piece", piece), self.assertRaises(InterruptedError):
                    check.replay(study, quick, seeds)
                self.assertEqual(chosen, [want or whole[-1]], f"MISMATCH piece of {study}")
            with self.assertRaisesRegex(ValueError, "MISMATCH no record", msg="MISMATCH accepted an unknown seed"):
                check.replay(study, False, [min(expected), 1])

    def setUp(self):
        # What a replay builds and announces is tested in runs/test_recheck.py.
        start = mock.patch.object(check, "begin", return_value={})
        self.begin = start.start()
        self.addCleanup(start.stop)

    def test_arguments(self):
        piece = "choose a piece of a --replay"
        for words, reason in ((["--quick"], piece), (["--seeds", "20031"], piece),
                              (["--replay", "e2-heads", "--quick", "--seeds", "20031"], "not allowed with"),
                              (["--replay", "e2-heads", "--seeds"], "expected at least one"), (["--replay", "e3"], "invalid choice"),
                              (["--cells"], "--cells belongs to"), (["--replay", "e2-clock", "--cells"], "--cells belongs to")):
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
            self.assertEqual(replay.call_args_list, [mock.call("e2-heads", *asked, False, None)], f"MISMATCH meaning of {words}")
        with mock.patch.object(check, "replay") as replay:
            check.main(["--replay", "e2/confirmation", "--quick", "--cells"])
        self.assertEqual(replay.call_args_list, [mock.call("e2/confirmation", True, None, True, None)], "MISMATCH meaning of --cells")

    def told(self, *args):
        """The lines of a replay and its refusal, if any."""
        text, failed = io.StringIO(), None
        with contextlib.redirect_stdout(text):
            try:
                check.replay(*args)
            except ValueError as error:
                failed = str(error)
        return text.getvalue().splitlines(), failed

    def test_cells(self):
        """The trained cells at 64 drawers run only on request, and the closing line counts them."""
        whole, exe, ran = s.e2["checksum"], check.programs[0], []

        def output(command, input=None):
            if input is None:
                return b"pairs"
            ran.append((command[1], command[3], command[5]))
            return json.dumps(dict(words=command[1:], processor_seconds=1, failed=None)).encode()

        self.addCleanup(os.chdir, os.getcwd())
        with (tempfile.TemporaryDirectory() as folder, mock.patch.multiple(check.recheck, **disk), mock.patch.object(check.subprocess, "check_output", output),
              mock.patch.object(check.runpy, "run_path", return_value=dict(checksum=whole, arrival=None))):
            os.chdir(folder)
            for n in ("16", "64"):
                for seed in ("1", "2"):
                    own = Path("runs/e2/confirmation", f"{n}-4-{seed}")
                    own.mkdir(parents=True)
                    (own / "stream.json").write_text(json.dumps(dict(command=[exe, "--generate", n, "4", seed, "9"], sha256=hashlib.sha256(b"pairs").hexdigest())))
                    for source in ("supplied", "trace", "gru"):
                        command = [exe, n, "4", seed, "9", source, "fixed"]
                        result = dict(words=command[1:], processor_seconds=2, failed=None, host_id="h")
                        (own / f"q1-{source}.json").write_text(json.dumps(dict(command=command, checksum=whole(result), result=result)))
            every = {(n, seed, source) for n in ("16", "64") for seed in ("1", "2") for source in ("supplied", "trace", "gru")}
            fast = {a for a in every if a[0] == "16" or a[2] == "supplied"}
            for args, arms, last in (
                    ((), fast, "8 of 12 recorded arms of e2/confirmation repeat, 0 differ, 0 skipped "
                                "and 4 trained cells at 64 drawers skipped, which --cells reruns"),
                    ((True,), {a for a in fast if a[1] == "1"}, "4 of 12 recorded arms of e2/confirmation repeat, 0 differ, 4 skipped on seeds 2 "
                                                                "and 4 trained cells at 64 drawers skipped, which --cells reruns"),
                    ((False, None, True), every, "12 of 12 recorded arms of e2/confirmation repeat, 0 differ, 0 skipped"),
                    ((True, None, True), {a for a in every if a[1] == "1"}, "6 of 12 recorded arms of e2/confirmation repeat, 0 differ, 6 skipped on seeds 2")):
                ran.clear()
                lines, failed = self.told("e2/confirmation", *args)
                self.assertEqual((sorted(ran), lines[-1], failed), (sorted(arms), last, None), f"MISMATCH cells with {args}")

    def test_startup(self):
        """One command answers for every arm of a stream of E1. The stand-in learner prints two."""
        def arm(name, value):
            return dict(name=name, T=4000, wrong100=[1], blocks=dict(host=[value], mean=[.5], wrong=[1]))

        def output(command):
            seed = int(command[3])
            return json.dumps(dict(world="flip" if command[4:] else "float/reset", seed=seed, stream_digest_md5=f"d{seed}", processor_seconds=1,
                                   arms=[*extra, arm("share/0.1", seed/8), arm("carry128/0.1", .5)])).encode()

        extra = []
        real = {path: check.runpy.run_path(path) for path in ("runs/e2/study.py", "runs/e1-clock/study.py")}
        self.addCleanup(os.chdir, os.getcwd())
        with (tempfile.TemporaryDirectory() as folder, mock.patch.multiple(check.recheck, **disk), mock.patch.object(check.subprocess, "check_output", output),
              mock.patch.object(check.runpy, "run_path", real.get)):
            os.chdir(folder)
            root = Path("runs/e1-startup")
            for world in ("flip", "float-reset"):
                (root / world).mkdir(parents=True)
                for seed in (31, 32, 101, 102):
                    command = [check.chains, "--startup", "--seed", str(seed), *(["--flip"] if world == "flip" else [])]
                    arms = {name: dict(T=4000, blocks=dict(host=[value], mean=[.5])) for name, value in (("share/0.1", seed/8), ("carry128/0.1", .5))}
                    (root / world / f"{seed}.json").write_text(json.dumps(dict(world=world.replace("-", "/"), seed=seed, stream_digest_md5=f"d{seed}",
                        processor_seconds=2, commit="c", settings_sha256="s", command=" ".join(command), arms=arms)))
            (root / "settings.json").write_text(json.dumps(dict(development=[31, 32])))
            for args, last in (((), "16 of 16 recorded arms of e1-startup repeat, 0 differ, 0 skipped"),
                               ((True,), "8 of 16 recorded arms of e1-startup repeat, 0 differ, 8 skipped on seeds 32 102"),
                               ((False, [32]), "4 of 16 recorded arms of e1-startup repeat, 0 differ, 12 skipped on seeds 31 101 102")):
                lines, failed = self.told("e1-startup", *args)
                self.assertEqual((lines[-1], failed), (last, None), f"MISMATCH replay of chains with {args}")
            path = root / "flip/31.json"
            good = json.loads(path.read_text())
            bad = copy.deepcopy(good)
            bad["arms"]["share/0.1"]["T"] = 5000
            path.write_text(json.dumps(bad))
            lines, failed = self.told("e1-startup", False, [31])
            self.assertEqual((lines[-1], failed), ("3 of 16 recorded arms of e1-startup repeat, 1 differ, 12 skipped on seeds 32 101 102",
                                                   f"MISMATCH replay {path} share/0.1"), "MISMATCH a changed chain")
            at = lines.index(f"{path} share/0.1 1 False")
            self.assertEqual(lines[at+2], "  other changes: 1, first T 5000 -> 4000", "MISMATCH explanation of a changed chain")
            # Another stream changes every arm.
            path.write_text(json.dumps(dict(good, stream_digest_md5="other")))
            self.assertIn("2 of 16 recorded arms of e1-startup repeat, 2 differ", self.told("e1-startup", False, [31])[0][-1], "MISMATCH another stream")
            # An arm that the learner no longer prints would otherwise go unmentioned.
            more = dict(good, arms={**good["arms"], "restart128/0.1": good["arms"]["carry128/0.1"]})
            for wrong, says in ((dict(good, command=good["command"].replace("--flip", "")), "program"),
                                (dict(good, command=good["command"].replace("e1_chain", "e1_cells")), "program"), (more, "arms")):
                path.write_text(json.dumps(wrong))
                self.assertRegex(self.told("e1-startup", False, [31])[1] or "", f"^MISMATCH {path} {says}$", f"MISMATCH accepted another {says}")
            path.write_text(json.dumps(good))
            for twice in ("share/0.1", "carry128/0.1"):
                extra.append(arm(twice, .9))
                self.assertRegex(self.told("e1-startup", False, [31])[1] or "", "^MISMATCH .* arms$", "MISMATCH accepted an arm printed twice")
                extra.clear()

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
        with (tempfile.TemporaryDirectory() as folder, mock.patch.multiple(check.recheck, **disk),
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
            self.assertEqual(self.begin.call_args_list, [mock.call({exe}, "commit", None)], "MISMATCH programs of a replay")
            self.begin.return_value = {str(path): "other" for path in [next(Path("runs").glob("**/count.json"))]}
            self.assertIn("MISMATCH a program changed", replay()[2] or "", "MISMATCH accepted another program")
            self.begin.return_value = {}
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
