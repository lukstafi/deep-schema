"""Hand checks of runs/e2-centre. No learner runs and nothing under runs/ is written."""
import unittest
from unittest.mock import patch

import study
import tables


def run(errors, final=0., half=0., T=None):
    """A made-up record of blocks on the doubling grid."""
    return dict(blocks=[[at, d] for at, d in errors], final=[0, final], selection=half, T=T, fine=T)


class Rules(unittest.TestCase):
    def given(self, today, new, rule):
        with patch.object(study, "all_saved", lambda n, source, step: today if step == "today" else new):
            return rule()

    def test_exact(self):
        old = [run([], final=.004)]*3
        good = run([(8192000, .1), (16384000, .001), (32768000, .001)], final=.001)
        relapse = run([(16384000, .001), (32768000, .01)], final=.001)
        self.assertTrue(self.given(old, [good]*3, study.exact_beliefs)["yes"])
        self.assertFalse(self.given(old, [good, good, relapse], study.exact_beliefs)["yes"], "MISMATCH a relapse")
        weak = self.given(old, [dict(good, final=[0, .003])]*3, study.exact_beliefs)
        self.assertEqual((weak["yes"], weak["no"]), (False, True), "MISMATCH a clear no")

    def test_handed(self):
        for times, yes in (((1, 1, None), True), ((1, None, None), False)):
            self.assertEqual(self.given(None, [run([], T=t) for t in times], study.handed_items)["yes"], yes, "MISMATCH most")

    def test_no_worse(self):
        old = [run([], .001, .001, t) for t in (1000, 2000, 4000)]
        for new, yes in (((.00109, .001, 2000), True), ((.00112, .001, 2000), False), ((.001, .00112, 2000), False), ((.0005, .0005, 4000), False)):
            self.assertEqual(self.given(old, [run([], *new)]*3, study.no_worse)["yes"], yes, f"MISMATCH {new}")
        missed = [run([], .0005, .0005, t) for t in (1000, 1000, None)]
        self.assertFalse(self.given(old, missed, study.no_worse)["yes"], "MISMATCH an arrival lost")

    def cells(self, new, final=None, before=(None,)*3, T=(None,)*3, handed=(1000,)*3):
        """The rule for the trace cell at 64 with a factor of 1.2. Every error with today's step is
        0.01, and `new` are the second-half errors with centred heads, by default the final ones too."""
        runs = {"today": [run([], .01, .01, t) for t in before], "centred": [run([], f, e, t) for e, f, t in zip(new, final or new, T)]}
        given = lambda n, source, step: [run([], T=t) for t in handed] if source == "supplied" else runs[step]
        with patch.object(study, "all_saved", given), patch.object(study, "chance", lambda *_: 1.2):
            return study.trained_cells()["64 trace"]

    def test_cells(self):
        for new, says in (((.008, .008, .008), "gain"), ((.0085, .0085, .0085), "no clear difference"), ((.001, .001, .0101), "no clear difference"),
                          ((.0125, .0125, .0125), "loss"), ((.1, .1, .0099), "no clear difference")):
            self.assertEqual(self.cells(new)["says"], says, f"MISMATCH cells {new}")

    def test_cells_final(self):
        """The second half alone clears the limit on every stream, and the final error goes the other way."""
        for new, final in ((.005, .011), (.02, .009)):
            self.assertEqual(self.cells((new,)*3, final=(final,)*3)["says"], "no clear difference", f"MISMATCH final {final}")

    def test_cells_lose_an_arrival(self):
        for T, says in (((5, None, None), "no clear difference"), ((5, 5, None), "gain")):
            self.assertEqual(self.cells((.005,)*3, before=(5, 5, None), T=T)["says"], says, f"MISMATCH arrivals {T}")

    def test_cells_arrive(self):
        for T, arrival, twice in (((None,)*3, "none", None), ((None, 5, None), "one", None), ((1000, 3000, None), "most", True), ((2001, 2001, 1), "most", False)):
            own = self.cells((.001,)*3, T=T)
            self.assertEqual((own["arrival"], own["within_twice"]), (arrival, twice), f"MISMATCH arrival {T}")
        for handed, twice in (((1000, 1000, None), True), ((1000, None, None), None)):
            self.assertEqual(self.cells((.001,)*3, T=(2000,)*3, handed=handed)["within_twice"], twice, f"MISMATCH handed {handed}")

    def test_cells_checked(self):
        """check.py compares the arrivals of a cell and of the handed items as study.py does."""
        check = study.fresh.found.runpy.run_path("runs/e2-centre/check.py")["within_twice"]
        for T in ((None,)*3, (None, 5, None), (1000, 3000, None), (2001, 2001, 1), (2000,)*3):
            for handed in ((1000,)*3, (1000, 1000, None), (500, 1501, None), (1000, None, None), (None,)*3):
                self.assertEqual(check(T, handed), self.cells((.001,)*3, T=T, handed=handed)["within_twice"], f"MISMATCH checked {T} {handed}")

    def test_items(self):
        r = dict(items=[1], growth=dict(events=[]), blocks=[[0, .1, 0, 0, 0, 0, [], [[0, 0, 5, .2]]]], final=[0, .3, 0, 0, 0, 0, [], []])
        self.assertEqual(study.made(r), study.made(dict(r, T=5, blocks=[[0, .9, *r["blocks"][0][2:]]])), "MISMATCH heads count")
        self.assertNotEqual(study.made(r), study.made(dict(r, removals=[[1, 2, 3, 4]])), "MISMATCH a removal")


    def test_begins(self):
        after = [[5000, .4], [25000, .5], [31000, .6]]
        old, whole = dict(blocks=[[0, .1], [20000, .2], [50000, .3]], after=after), [[0, .1], [20000, .2]]
        for blocks, updates, failed, yes in ((whole, 40000, None, True), ([[0, .1]], 40000, None, False), ([[0, .1], [20000, .3]], 40000, None, False),
                                             ([[0, .1]], 15000, None, False), (whole, 40000, 39000, False)):
            r = dict(blocks=blocks, after=after[:2], head_updates=updates, failed=failed)
            self.assertEqual(study.begins(r, old, 40000), yes, "MISMATCH a prefix")

    def test_begins_after(self):
        """Only a block after an admission differs, or is not there."""
        old = dict(blocks=[[0, .1]], after=[[5000, .4], [25000, .5]])
        for after, yes in (([[5000, .4], [25000, .5]], True), ([[5000, .4], [25000, .6]], False), ([[5000, .4]], False)):
            r = dict(blocks=[[0, .1]], after=after, head_updates=40000, failed=None)
            self.assertEqual(study.begins(r, old, 40000), yes, "MISMATCH a block after an admission")

    def test_acceptable(self):
        good = dict(stream_digest="d", failed=None, head_updates=study.pulls[256], items=[1], growth=dict(events=[]), blocks=[[0, .1, 0, 0, 0, 0, [], []]],
                    final=[0, .1, 0, 0, 0, 0, [], []])
        study.acceptable("", good, 256, "d", None)
        for says, change, old in (("stream", dict(stream_digest="e"), None), ("unfinished", dict(failed=7, head_updates=7, final=None), None),
                                  ("unfinished", dict(head_updates=7), None), ("items", dict(items=[2]), good)):
            with self.assertRaisesRegex(ValueError, "MISMATCH .*" + says, msg=f"MISMATCH accepted {change}"):
                study.acceptable("", good | change, 256, "d", old)

    def test_gate(self):
        """One centred record of another program stops the phases that rest on it."""
        with patch.object(study.fresh, "load", lambda path: dict(program="old" if "20032" in str(path) else "new")):
            with self.assertRaisesRegex(ValueError, "MISMATCH program", msg="MISMATCH accepted another program"):
                study.made_by_this("oracle", "new")
        with patch.object(study.fresh, "load", lambda path: dict(program="new")):
            study.made_by_this("oracle", "new")


class Commands(unittest.TestCase):
    def test_words(self):
        for n in (16, 64, 256):
            for source in study.sources:
                today, new = (study.command(n, 20031, source, step) for step in ("today", "centred"))
                self.assertEqual(new, [*today, "step=centred"], "MISMATCH one word more")
        self.assertEqual(study.command(16, 20031, "first-half", "today")[-1], "copies=first")
        self.assertEqual(study.command(256, 20031, "first-half", "today")[7], "128", "MISMATCH limit")
        self.assertEqual(study.command(256, 20031, "found-wide", "today")[7], "512", "MISMATCH limit")


    def test_cell_records(self):
        """The commands are those of the recorded arms, and a replay is held to a record that exists."""
        for n in study.small:
            for source in study.cells:
                self.assertEqual(study.command(n, 20031, source, "centred"), [*study.command(n, 20031, source, "today"), "step=centred"], "MISMATCH a cell")
        for n, seed, source, step in study.jobs("cells-replay"):
            self.assertIsNotNone(study.saved(n, seed, source, step), "MISMATCH nothing to repeat")
        own = [study.path(*job) for phase in ("cells", "cells-today") for job in study.jobs(phase)]
        self.assertEqual((len(own), len(set(own))), (16, 16), "MISMATCH two runs in one place")
        self.assertTrue(all(study.root / "cells" in p.parents for p in own), "MISMATCH a run among the older records")


class Tables(unittest.TestCase):
    def test_grown(self):
        """At 16 drawers handles 0 to 3 and 4 to 7 are two groups of drawers' left and right pulls."""
        owner = study.fresh.found.owners(16)
        a, b = [h for h in range(32) if owner[h] == 0][:2]
        c = next(h for h in range(32) if owner[h] == 1)
        r = dict(growth=dict(events=[[1000, a, 0, .1, None], [1000, b, 1, .1, None], [3000, c, 2, .1, None]]),
                 removals=[[2000, b, 1000, a]], items=[dict(host=a, looked=2000), dict(host=c, looked=None)])
        early, late = (tables.grown(16, r, end) for end in (1500, 5000))
        self.assertEqual((early["made"], early["copies_made"], early["removed"], early["missed"], early["not_ready"]), (2, 1, 0, 5, 6))
        self.assertEqual((late["made"], late["removed"], late["wrongly_removed"], late["missed"], late["not_ready"], late["admission_steps"]),
                         (3, 1, 0, 4, 5, 2))

    def test_today_is_the_look(self):
        """Today's step gives the figures that the first look wrote down before."""
        for kind, text in (("convention", .00484), ("sticking", .01823)):
            self.assertAlmostEqual(tables.alone(256, kind, "today", [32000], 0)[0], text, 5, "MISMATCH the look")

    def test_lengths(self):
        self.assertEqual([round(tables.world(n)[2]["today"], 1) for n in (16, 64, 256)], [3.3, 10.1, 37.3], "MISMATCH the look")


if __name__ == "__main__":
    unittest.main()
