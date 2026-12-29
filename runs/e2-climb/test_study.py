"""Exact fixtures only. No learner jobs or output files."""
import json
import unittest

import study as s


def record(phase, seed, arm):
    path = s.recovery["root"] / phase / str(seed) / f"{arm}.json"
    return json.loads(path.read_text())["result"]


class Study(unittest.TestCase):
    def test_seeds(self):
        s.check_seeds(s.settings["choose"], s.report)
        fresh, small = s.report[64], s.report[16]
        for bad in ({64: [20031, *fresh[1:]], 16: small}, {64: [20051, *fresh[1:]], 16: small},
                    {64: fresh[:1], 16: small}, {64: fresh}, {64: small, 16: fresh}):
            with self.assertRaisesRegex(ValueError, "MISMATCH seed", msg="MISMATCH seeds"):
                s.check_seeds(s.settings["choose"], bad)

    def test_miss(self):
        for n in (16, 64):
            self.assertLess(s.miss(n, (1/n, 1-1/n)), 1e-12, "MISMATCH true climb")
        # A frozen value stays at 1/64. The truth ends just short of one.
        self.assertAlmostEqual(s.miss(64, (0, 1)), 63/64 - (63/64)**257, msg="MISMATCH frozen")

    def test_bound(self):
        # A line that settles at 9/8 passes the truth unless its value is kept below one.
        line = (9/8/32, 31/32)
        self.assertGreater(s.miss(64, line), 0.12, "MISMATCH bare line")
        value, worst = 1/64, 0
        for g in range(2, 258):
            value = min(1, line[0] + line[1]*value)
            worst = max(worst, abs(value - (1 - (63/64)**g)))
        self.assertEqual(round(s.miss(64, line, True), 12), round(worst, 12), "MISMATCH bound")

    def test_supplied(self):
        # The exact climb has diagnostics but no grid, fit inputs or chosen grouping.
        items = [dict(host=64, kind="sticking", item=0.001, largest=1.5, line=[1/64, 63/64]),
                 dict(host=0, kind="convention", item=0.25, largest=1.25, line=[0, 1])]
        kind = dict(head=0.25, item=0.25)
        block = dict(D=0.25, coin=0.25, convention=kind, sticking=kind, gaps=[[1, 0.25]]*5,
                     bias=[None, 1, 2, 3, 4], items=items)
        out = s.row(64, 1, "idle", dict(failed=None, blocks=[block]))
        self.assertEqual([out[k] for k in ("sticking_largest", "convention_largest", "later_bias",
                          "items", "climbed", "climbed_bounded", "accurate")],
                         [1.5, 1.25, 4, 1, 1, 1, 1], "MISMATCH supplied control")
        self.assertNotIn("arrival", out)

    def test_arrival(self):
        # One recorded seed ended below the target without arriving, one the reverse.
        for seed, below, at in ((20051, True, None), (20052, False, 4096000)):
            r = record("report", seed, "learned")
            self.assertEqual((r["blocks"][0]["D"] < s.pins[64], s.arrival(64, r["grid"])),
                             (below, at), "MISMATCH arrival")
        self.assertEqual(s.arrival(64, [(1, 0), (2, 1), (4, 0), (8, 0)]), 4, "MISMATCH sustained")

    def test_verdict(self):
        def met(**change):
            base = dict(failed=0, D=0.0064, below=6, arrivals=6, seeds=10)
            return s.verdict(64, dict(base, **change))["all_met"]
        self.assertTrue(met(), "MISMATCH verdict")
        for change in (dict(D=float(s.pins[64])*1.0001), dict(below=5), dict(arrivals=5), dict(failed=1)):
            self.assertFalse(met(**change), f"MISMATCH verdict {change}")

    def test_summary(self):
        a = dict(drawers=64, seed=1, arm="x", failed_at=None, D=0.25, below=1, arrival=None,
                 sticking_largest=2, climbed=3)
        b = dict(a, seed=2, D=0.75, below=0, arrival=8, sticking_largest=5)
        self.assertEqual(s.summarise([a, b]), dict(
            drawers=64, arm="x", seeds=2, failed=0, D=0.5, D_min=0.25, D_max=0.75, below=1,
            arrivals=1, sticking_largest=5, climbed=6), "MISMATCH summary")
        self.assertNotIn("D", s.summarise([a, dict(b, failed_at=3)]), "MISMATCH survivor mean")

    def test_row(self):
        r = record("report", 20051, "learned")
        for v in r["items"]:
            v.update(line=[v["offset"], v["slope"]], largest=1, variance=0)
        r["blocks"][0]["bias"] = [None, 1, 2, 3, 4]
        r["items"][-1].update(line=[1/64, 63/64], selected=[0])
        out = s.row(64, 20051, "learned", r)
        self.assertEqual((out["sticking_missed"], out["sticking_extra"]), (2, 1), "MISMATCH members")
        self.assertEqual((out["later"], out["later_bias"]), (r["blocks"][0]["gaps"][4][1], 4),
                         "MISMATCH gaps")
        self.assertGreaterEqual(out["climbed"], 1, "MISMATCH climbed")

    def test_anchor(self):
        for limit, old in (("false", "fit-200-0"), ("true", "fit-200-1")):
            block = dict(record("choose", 20031, old)["blocks"][0], bias=[])
            s.anchor(20031, "fit-200-"+limit, block)
            with self.assertRaisesRegex(ValueError, "MISMATCH anchor", msg="MISMATCH anchor"):
                s.anchor(20031, "fit-200-"+limit, dict(block, D=-1))

    def test_gate(self):
        for code, clean in (("old", True), ("new", False)):
            with self.assertRaisesRegex(ValueError, "MISMATCH commit", msg="MISMATCH gate"):
                s.recovery["committed"](dict(code="new"), code, clean)


if __name__ == "__main__":
    unittest.main()
