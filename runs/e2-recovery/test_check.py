"""Exact fixtures for check.py. No stream is generated and no learner runs."""
import copy
from fractions import Fraction
import unittest

import check


class Check(unittest.TestCase):
    def test_window(self):
        # Host 0, action 1 pulled at time 0 with outcome 1, then action 2 until the label.
        for wait, count in ((16, 1), (17, 0)):
            pairs = [3] + [4]*(wait-1) + [1]
            seen, opened, labels, successes = check.watch(pairs, len(pairs)-1, 0)
            self.assertEqual((seen[3], opened[3], seen[4]), (count, count, 1), "MISMATCH window")
            self.assertEqual((labels, successes), (1, 1), "MISMATCH labels")

    def test_latest(self):
        seen, *_ = check.watch([2, 3, 2, 0], 3, 0)
        self.assertEqual((seen[2], seen[3]), (1, 0), "MISMATCH latest occurrence")

    def test_ends(self):
        # The first pull has no pull before it. The boundary pull only watches.
        pairs = [0, 0, 0, 0]
        self.assertEqual(check.watch(pairs, 2, 0)[2], 2, "MISMATCH prefix ends")
        self.assertEqual(check.updates(pairs, 2, {0: set()}), {0: [1, 0]}, "MISMATCH first update")

    def test_select(self):
        def chosen(seen, opened, threshold):
            return check.select(seen, opened, 100, 50, Fraction(threshold))
        self.assertEqual(chosen([24, 24], [0, 12], "0.2"), [0], "MISMATCH support")
        self.assertEqual(chosen([23, 24], [0, 12], "0.2"), [], "MISMATCH support floor")
        self.assertEqual(chosen([24, 24], [0, 12], "0.25"), [], "MISMATCH equal threshold")

    def test_record(self):
        # Host 0 watches through pull 95. Its 48 outcomes copy the pull of action 1 just
        # before, and its own last outcome falls one example short of the floor. Then it
        # learns from three more, one of them after action 1.
        pairs = [2, 0, 3, 1]*24 + [2, 0, 0, 1] + [4]*91
        seen, *_ = check.watch(pairs, 95, 0)
        item = dict(host=0, kind="sticking", true=[1], selected=[1], support=seen,
                    prefix_labels=48, labels=2)
        none, idle, touch = (dict(offered=n, used=n) for n in (0, 2, 1))
        block = dict(convention=dict(idle=none, touch=none), sticking=dict(idle=idle, touch=touch))
        record = dict(command=["", "", "", "", "", "2", "0.2"], result=dict(
            items=[item], blocks=[block], source_updates=3, head_updates=190))
        check.compare(pairs, record)
        for field, value in (("support", [0]*256), ("support", seen[:4]), ("selected", [0, 1]), ("prefix_labels", 47),
                             ("labels", 3)):
            bad = copy.deepcopy(record)
            bad["result"]["items"][0][field] = value
            with self.assertRaisesRegex(ValueError, "MISMATCH 0 ", msg="MISMATCH "+field):
                check.compare(pairs, bad)
        bad = copy.deepcopy(record)
        bad["result"]["source_updates"] = 4
        with self.assertRaisesRegex(ValueError, "MISMATCH item updates", msg="MISMATCH total"):
            check.compare(pairs, bad)
        record["command"][6] = "0"
        check.compare(pairs, record)

    def test_commands(self):
        folder = check.root / "report" / "20051"
        command = check.commands("report", 20051)["learned"]
        check.load(folder / "learned.json", command)
        for name in ("delayed", "stream"):
            with self.assertRaisesRegex(ValueError, "MISMATCH .* command", msg="MISMATCH command"):
                check.load(folder / f"{name}.json", command)
        # Every stream and every run is there and has the command that the settings give, also
        # the 18 that repeat the growth study's learner. The replay in runs/e2-grouping reruns
        # the files it finds, so it would skip an absent one without a word.
        repeated = 0
        for phase in ("choose", "report"):
            for seed in check.settings[phase]:
                files = {p.stem for p in (check.root / phase / str(seed)).glob("*.json")} - {"stream"}
                check.load(check.root / phase / str(seed) / "stream.json", check.generator(seed))
                jobs = check.commands(phase, seed)
                self.assertEqual(set(jobs), files, "MISMATCH runs")
                for name, command in jobs.items():
                    check.load(check.root / phase / str(seed) / f"{name}.json", command)
                    repeated += command[0] == check.study["e2"]["exe"]
        self.assertEqual(repeated, 18, "MISMATCH runs of the growth study's learner")


if __name__ == "__main__":
    unittest.main()
