"""Exact fixtures only. No learner jobs or output files."""
import copy
import hashlib
from math import log
import unittest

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


if __name__ == "__main__":
    unittest.main()
