"""Exact fixtures only. Learners run on streams of a few thousand pulls to compare one
command with another, never to judge an error. No output files."""
import copy
import json
import subprocess
import unittest
from unittest import mock

import check
import study as s

SQUARES = ["update=squares:0:value", "group=evidence:0.001:A/8"]


def learn(source, *words, steps=24000, mode="fixed", step="0.1", look=40, cap=32):
    if not hasattr(learn, "data"):
        learn.data = subprocess.check_output([s.e2["exe"], "--generate", "16", "4", "20031", "24000"])
    words = [*words, f"look={look}"] if SQUARES[0] in words else words
    command = [s.e2["exe"], "16", "4", "20031", str(steps), source, mode, str(cap), "visits", "pair", step,
               s.e2["pins"]()[16], *words]
    return subprocess.run(command, input=learn.data[:steps+1], capture_output=True)


def result(*args, **kwargs):
    out = learn(*args, **kwargs)
    if out.returncode:
        raise ValueError(out.stderr.decode())
    r = json.loads(out.stdout)
    return {k: v for k, v in r.items() if k not in ("processor_seconds", "steps_per_second", "peak_heap_bytes")}


def item(host, born, part=0, error=0.001, looked=9, missed=0, extra=0, copy=0):
    return dict(host=host, admitted=born, part=part, error=error, looked=looked, missed=missed,
                extra=extra, copy=copy, trained=5)


class Driver(unittest.TestCase):
    def test_refusals(self):
        for words in (["look=5"], ["update=squares:0:value"], [*SQUARES, "carry=restart"], [*SQUARES, SQUARES[0]],
                      ["update=pairs", SQUARES[1]], ["update=squares:nan:value", SQUARES[1], "look=5"],
                      ["update=squares:0:value", SQUARES[1], "look=0"], ["schedule=0@5"], ["heads=again"], ["5"],
                      ["update=squares:0.5:value", SQUARES[1], "look=5"],
                      # The next float after 0.5 still rounds to a first weight of zero.
                      ["update=squares:0.5000000000000001:value", SQUARES[1], "look=1"],
                      ["update=squares:-1:value", SQUARES[1], "look=5"]):
            self.assertIn(b"Invalid_argument", learn("supplied", *words).stderr, f"MISMATCH accepted {words}")
        many = ",".join(f"{a}@0" for a in range(9))
        self.assertIn(b"schedule order or length", learn("scheduled", *SQUARES, "schedule="+many, cap=8).stderr,
                      "MISMATCH accepted nine items for eight places")
        for text in ("0@9,1@5", "0@5,0@9", "32@5", "0@-1", "0", ""):
            self.assertIn(b"Invalid_argument", learn("scheduled", *SQUARES, "schedule="+text).stderr,
                          f"MISMATCH accepted schedule {text}")
        self.assertIn(b"Invalid_argument", learn("scheduled", *SQUARES).stderr, "MISMATCH missing schedule")
        self.assertIn(b"pruning needs", learn("prune", *SQUARES, mode="parallel").stderr, "MISMATCH pruned watchers")
        self.assertEqual(learn("prune", "update=pairs", mode="parallel").returncode, 0, "MISMATCH recorded pruning")
        self.assertIn(b"Invalid_argument", learn("supplied", *SQUARES, step="0.15").stderr, "MISMATCH idle step")
        self.assertIn(b"Invalid_argument", learn("oracle", "update=pairs").stderr, "MISMATCH no items")

    def test_details(self):
        # Asking for the item records changes nothing else.
        plain, detailed = result("supplied", step="0.15"), result("supplied", "update=pairs", step="0.15")
        items = detailed.pop("items")
        self.assertEqual(plain, detailed, "MISMATCH recorded output")
        self.assertEqual(sum(v["trained"] for v in items), plain["source_updates"], "MISMATCH old labels")

    def test_schedule(self):
        # A supplied item is one scheduled at the start.
        supplied = result("supplied", *SQUARES)
        hosts = ",".join(f"{v['host']}@0" for v in supplied["items"])
        self.assertEqual(result("scheduled", *SQUARES, "schedule="+hosts), supplied, "MISMATCH schedule at 0")
        self.assertEqual(result("supplied", *SQUARES, "heads=restart"), supplied, "MISMATCH restart at 0")

    def test_restart(self):
        words = [*SQUARES, "schedule=0@0,16@12000"]
        kept, restarted = (result("scheduled", *words, *w) for w in ([], ["heads=restart"]))
        self.assertEqual(kept["items"], restarted["items"], "MISMATCH items under restart")
        # A block scores the 10,000 pulls from its checkpoint on.
        before, after = ([b for b in r["blocks"] if b[0] + 10000 <= 12000] for r in (kept, restarted))
        self.assertTrue(before and before == after, "MISMATCH restart before admission")
        self.assertNotEqual(kept["final"], restarted["final"], "MISMATCH restart without effect")

    def test_looks(self):
        r = result("scheduled", *SQUARES, "schedule=0@0,17@9000,3@23900,24@23900")
        data = learn.data
        for v in r["items"]:
            found = check.rebuild(data, dict(v, drawers=16), "evidence:0.001:A/8", 40)
            self.assertEqual({k: v.get(k) for k in found}, found, "MISMATCH look")
        self.assertEqual([v["looked"] is None for v in r["items"]], [False, False, True, True], "MISMATCH unfinished")
        self.assertEqual([len(v["true"]) for v in r["items"]], [8, 2, 8, 0], "MISMATCH true pulls")


class Check(unittest.TestCase):
    def test_window(self):
        # Pair 3 lies four pulls before the label, inside a window of 4 and outside one of 3.
        data = bytes([3, 4, 4, 5, 1])
        self.assertEqual(check.look(data, 0, 0, 1, 4), ([1], {3: [1], 5: [1]}, 4), "MISMATCH check window")
        self.assertEqual(check.look(data, 0, 0, 1, 3), ([1], {5: [1]}, 4), "MISMATCH check window")

    def test_admission(self):
        # The pull of the admission is no label but is history. The second label is missing.
        self.assertEqual(check.look(bytes([1, 1, 3, 0]), 0, 1, 2, 4), ([0], {1: [0], 3: [0]}, None),
                         "MISMATCH check admission")


class Study(unittest.TestCase):
    def test_seeds(self):
        s.check_seeds(s.settings["pilot"], s.report)
        for n, seed in ((64, 20031), (64, 20090), (16, 20201)):
            bad = {**s.report, n: [seed, *s.report[n][1:]]}
            with self.assertRaisesRegex(ValueError, "MISMATCH seed", msg="MISMATCH seeds"):
                s.check_seeds(s.settings["pilot"], bad)

    def test_arms(self):
        old = s.arm(16, 1, "residual-age", 32, old=True)
        self.assertEqual(old[5:11] + old[12:], ["residual-age", "parallel", "32", "visits", "pair", "0.15",
                                                "update=pairs"], "MISMATCH old arm")
        new = s.arms(64, 1)
        self.assertEqual(new["found-new"][12:], [*SQUARES, "look=1024"], "MISMATCH new arm")
        self.assertEqual(new["restart"], [*new["found-new"], "heads=restart"], "MISMATCH restart arm")
        self.assertNotIn("frozen-new", s.arms(16, 1), "MISMATCH frozen at 16")

    def test_replays(self):
        # Hosts 9 and 12 share a convention at 16 drawers, 17 and 16 a drawer.
        growth = dict(events=[[1000, 9, 0, .2, None], [1000, 17, 1, .1, None], [2000, 12, 2, .2, None],
                              [3000, 16, 3, .1, None]])
        jobs = {k: v[-1] for k, v in s.replays(16, 1, growth, True).items()}
        self.assertEqual(jobs, dict(first="schedule=9@1000,17@1000", early="schedule=9@0,17@0,12@0,16@0",
                                    again="schedule=9@1000,17@1000,12@2000,16@3000"), "MISMATCH schedules")
        self.assertEqual(s.replays(16, 1, dict(events=[]), True), {}, "MISMATCH nothing found")

    def test_same(self):
        r = dict(growth=dict(events=[1]), blocks=[1], final=2, items=3)
        s.same({k: copy.deepcopy(r) for k in ("found-new", "restart", "again")})
        for name, change in (("restart", dict(growth=dict(events=[2]))), ("again", dict(blocks=[2])),
                             ("again", dict(items=4))):
            runs = {k: copy.deepcopy(r) for k in ("found-new", "restart", "again")}
            runs[name].update(change)
            with self.assertRaisesRegex(ValueError, "MISMATCH", msg=f"MISMATCH {name}"):
                s.same(runs)

    def test_items(self):
        final = [0, 0, 0, 0, 0, 0, [], [[17, 5, 1, .3], [16, 2, 1, .1], [0, 5, 1, .2]]]
        def live(host, born, chosen, true):
            return dict(host=host, born=born, looked=9, watched=1, trained=1, selected=chosen, true=true,
                        line=[1/16, 15/16])
        rows = s.item_rows(16, 1, "found-new", dict(final=final, items=[
            live(17, 5, [16], [16, 17]), live(16, 2, [16, 17, 3], [16, 17]), live(0, 5, [], [0])]))
        self.assertEqual([(r["host"], r["copy"], r["missed"], r["extra"], r["climbed"], r["error"]) for r in rows],
                         [(16, 0, 0, 1, 1, .1), (17, 1, 1, 0, 1, .3), (0, 0, 1, 0, None, .2)], "MISMATCH items")

    def test_nothing_found(self):
        # No handle has 512 labels after 12,000 pulls, so the creation test cannot pass.
        r = json.loads(learn("residual-age", *SQUARES, steps=12000, mode="parallel").stdout)
        self.assertEqual(r["items"], [], "MISMATCH empty fixture")
        with mock.patch.object(s.climb, "write") as write:
            total, = s.tables("", {(16, 1): {"found-new": r}})
        causes = next(rows for name, rows in (c.args for c in write.call_args_list) if name == "causes.csv")
        self.assertEqual([(c["items"], c["state"]) for c in causes], [(0, "missing")]*6, "MISMATCH empty causes")
        self.assertEqual((total["causes"], total["missing"], total["known_at_last_check"]), (6, 6, 0),
                         "MISMATCH empty totals")

    def test_state(self):
        good = item(0, 1)
        for items, head, old, name in (
                ([], 0, False, "missing"), ([item(0, 1, looked=None)], 0, False, "watching"),
                ([item(0, 1, missed=1)], 0, False, "wrong"), ([item(0, 1, error=.005)], 0, False, "inaccurate"),
                ([good], .01, False, "unread"), ([good], .009, False, "read"),
                # The best item answers for its cause, and an old item never looks.
                ([item(0, 1, error=.004, extra=1), good], 0, False, "read"),
                ([item(0, 1, looked=None, missed=None, extra=None)], 0, True, "read")):
            self.assertEqual(s.state(items, head, old), name, f"MISMATCH state {name}")

    def test_verdict(self):
        good = dict(drawers=64, arm="found-new", failed=0, D=0.0064, below=6, arrivals=6, seeds=10)
        self.assertTrue(s.verdicts([good])["64"]["found-new"]["all_met"], "MISMATCH verdict")
        for change in (dict(D=float(s.climb.pins[64])*1.0001), dict(below=5), dict(arrivals=5), dict(failed=1)):
            self.assertFalse(s.verdicts([{**good, **change}])["64"]["found-new"]["all_met"],
                             f"MISMATCH verdict {change}")

    def test_summary(self):
        row = dict(drawers=16, seed=1, arm="a", failed_at=None, D=1.0, arrival=5, fine=None, unread=2,
                   last_cause=7, least_trained=3, sticking=0.5, sticking_item=None)
        out = s.summarise([row, dict(row, seed=2, D=3.0, arrival=None, last_cause=4, least_trained=1)])
        self.assertEqual((out["D"], out["D_max"], out["arrivals"], out["fine_arrivals"], out["unread"],
                          out["last_cause"], out["least_trained"], out["sticking_item"]),
                         (2.0, 3.0, 1, 0, 4, 7, 1, None), "MISMATCH summary")
        self.assertNotIn("D", s.summarise([row, dict(row, failed_at=9)]), "MISMATCH survivor mean")


if __name__ == "__main__":
    unittest.main()
