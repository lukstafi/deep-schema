"""Exact fixtures only. No learner runs and no output files."""
import copy
import unittest

import study as s


def arm(events=(), T=5000, fits=100, blocks=(.2, .1, .1), failed=None):
    return dict(failed=failed, T=T, test_fits=fits, half=dict(host=.01), blocks=dict(host=list(blocks), mean=list(blocks)),
                events=[dict(at=at, kind=kind, since_change=since, path=str(i)) for i, (at, kind, since) in enumerate(events)])


def arms(**changes):
    return {name: arm(**changes.get(name.split("/")[0], {})) for name in s.names}


class Study(unittest.TestCase):
    def test_seeds(self):
        used = [set(range(a, b+1)) for a, b in (s.settings[k] for k in ("development", "hint", "fresh"))]
        self.assertEqual([len(u) for u in used], [3, 30, 30], "MISMATCH seeds")
        self.assertEqual(len(set.union(*used)), 63, "MISMATCH seeds overlap")

    def test_designed(self):
        good = dict(seed=101, steps=100000, arms=arms())
        s.designed(101, good)
        for change in (dict(seed=102), dict(steps=1), dict(arms={})):
            with self.assertRaisesRegex(ValueError, "MISMATCH design", msg="MISMATCH accepted a design"):
                s.designed(101, {**good, **change})

    def test_paired(self):
        first = (2000, "independent", 600)
        same = dict(carry128=dict(events=[first]), restart128=dict(events=[first, (3000, "constant", 512)], blocks=(.2, .1, .3)))
        s.paired(arms(**same))
        for says, change in (("first", dict(events=[(2000, "independent", 601)])), ("first", dict(events=[])),
                             ("early", dict(events=[first], blocks=(.2, .3, .1)))):
            with self.assertRaisesRegex(ValueError, "MISMATCH " + says, msg=f"MISMATCH accepted {says}"):
                s.paired(arms(**{**same, "restart128": change}))
        with self.assertRaisesRegex(ValueError, "MISMATCH early", msg="MISMATCH accepted idle"):
            s.paired(arms(restart128=dict(blocks=(.2, .1, .3))))

    def test_repeats(self):
        old = s.json.loads(s.Path("runs/e1-startup/flip/101.json").read_text())["arms"]
        own = {name: dict(copy.deepcopy(old[name]), name=name) for name in s.names if name in old}
        self.assertEqual(len(own), 8, "MISMATCH older arms")
        s.repeats("flip", 101, own)
        own["carry128/0.1"]["test_fits"] += 1
        with self.assertRaisesRegex(ValueError, "MISMATCH record", msg="MISMATCH accepted a changed record"):
            s.repeats("flip", 101, own)

    def test_table(self):
        useful, copied = (1000, "independent", 600), (2000, "dependent", 520)
        runs = [dict(arms=arms(carry128=dict(events=[useful, copied, copied]), restart128=dict(events=[useful, copied], T=4000))),
                dict(arms=arms(carry128=dict(events=[useful]), restart128=dict(events=[useful, copied, copied], T=None))),
                dict(arms=arms(carry128=dict(failed=7)))]
        lines = s.table("t", runs).splitlines()
        self.assertEqual(lines[3], "Share 0.1, complete seeds 2/3", "MISMATCH complete")
        self.assertEqual(lines[4], "discard128/0.1 0 0 2 5000 — 100.0 0.01000000", "MISMATCH empty arm")
        self.assertEqual(lines[5], "carry128/0.1 2 2 2 5000 560.0 100.0 0.01000000", "MISMATCH carry")
        self.assertEqual(lines[6], "restart128/0.1 2 3 1 4000 552.0 100.0 0.01000000", "MISMATCH restart")
        self.assertEqual(lines[7], "  Δ redundant +0.50±1.50, on 1 seeds fewer and 1 more. Δ useful +0.00±0.00. ΔT -1000.00±— on 1",
                         "MISMATCH differences")


if __name__ == "__main__":
    unittest.main()
