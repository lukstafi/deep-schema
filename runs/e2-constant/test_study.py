"""Exact fixtures only. No learner runs, and only a temporary file is written. Run it with python3 -B from the
root of the checkout, after a build."""
import contextlib
import io
import json
from math import log
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import check
import rule
import study
import tables

setting = study.settings["rule"]


def rows(**own):
    """Three streams that hold every condition, but for what is given."""
    base = dict(not_ready=0, coin_items=0, wrongly_removed=0, copies_made=0, T=64, fine=40, D=1., second_half=1., check_D=1.)
    return [dict(base, seed=seed, **{k: v[i] if isinstance(v, list) else v for k, v in own.items()}) for i, seed in enumerate(study.seeds)]


class Rule(unittest.TestCase):
    old = rows(fine=50)

    def test_both_scripts(self):
        for n, own, fails in (
                (64, {}, []), (256, {}, []), (64, dict(fine=50), []), (256, dict(fine=50), ["sooner"]), (256, dict(fine=[40, 40, 99]), []),
                (256, dict(fine=[40, 50, 50]), ["sooner"]), (256, dict(fine=[40, 40, None]), ["fine"]), (64, dict(fine=[50, 51, 51]), ["fine"]),
                (256, dict(fine=60), ["fine", "sooner"]), (64, dict(T=[64, 64, None]), ["T"]), (256, dict(T=128), ["T"]),
                (16, dict(not_ready=[0, 1, 0]), ["not_ready"]), (64, dict(coin_items=[0, 0, 1]), ["coin_items"]),
                (64, dict(wrongly_removed=[1, 0, 0]), ["wrongly_removed"]), (64, dict(copies_made=[0, 0, 1]), ["copies_made"]),
                (64, dict(D=1.2), ["D"]), (16, dict(second_half=1.2), ["second_half"]), (16, dict(second_half=[1.3, 1.3, .7]), []),
                (256, dict(D=None, second_half=None), []), (256, dict(check_D=1.2), ["check_D"]), (64, dict(check_D=1.2), [])):
            for judge in (lambda *v: rule.judge(setting, *v), check.judge):
                self.assertEqual(judge(n, rows(**own), self.old)["fails"], fails, f"MISMATCH {n} {own}")

    def test_choice(self):
        """The leaner form unless it is later at 256 or worse anywhere, and no form if none passes."""
        for full, lean, choice in (({}, {}, "own-constant"), (dict(D=1.09), {}, "own-constant"), ({}, dict(D=1.09), "own-constant"),
                                   (dict(D=.9), dict(D=1.05), "constant"), (dict(fine=30), {}, "constant"), ({}, dict(fine=30), "own-constant"),
                                   (dict(D=2.), {}, "own-constant"), ({}, dict(D=2.), "constant"), (dict(D=2.), dict(D=2.), None)):
            own = {"waiting": self.old, "constant": rows(**full), "own-constant": rows(**lean)}
            by = {(n, form, seed): r for form, some in own.items() for n in study.pulls for seed, r in zip(study.seeds, some)}
            for name, verdict in (("tables", tables.verdict), ("check", check.verdict)):
                self.assertEqual(verdict(by)["choice"], choice, f"MISMATCH choice of {name}, {full} {lean}")

    def test_other_seeds(self):
        with self.assertRaisesRegex(ValueError, "MISMATCH seeds"):
            rule.judge(setting, 16, rows()[:2], rows())


class Rates(unittest.TestCase):
    """The learning rates added up, by hand. At 16 drawers it has 1,000 labels after 32,000 pulls."""
    def test_sum(self):
        owner = study.fresh.found.owners(16)
        a, b, convention = (next(h for h in range(32) if owner[h] == cause) for cause in (2, 3, 0))

        def run(looks, starts):
            return dict(items=[dict(host=h, looked=at) for h, at in looks], growth=dict(events=[[at, h] for at, h in starts]),
                        blocks=[[at, 0, 0, 0, 0, 0, [0]*10] for at in (32000, 96000)])
        for looks, starts, sums in (
                ([(a, 0)], [(0, a)], (100*log(2), 100*log(4))),
                # An item that watches first, and one that comes with a new start.
                ([(a, 32000)], [(0, a)], (None, 100*log(2))),
                ([(a, 32000)], [(32000, a)], (None, 100*log(3))),
                # Another item starts the step again, also one for a convention, which has no part in the mean.
                ([(a, 0), (convention, 32000)], [(0, a), (32000, convention)], (100*log(2), 100*log(2) + 100*log(3))),
                ([(a, 0), (b, 64000)], [(0, a), (64000, b)], (100*log(2), (100*log(3) + 2*100*log(2))/2)),
                ([(convention, 0), (a, None)], [(0, convention)], (None, None))):
            r = run(looks, starts)
            for at, own in zip((32000, 96000), sums):
                for value in (tables.rates(16, r, at), check.curve(16, r)[at]["rates"]):
                    if own is None:
                        self.assertIsNone(value, f"MISMATCH rates before an item {looks}")
                    else:
                        self.assertAlmostEqual(value, own, 9, f"MISMATCH rates {looks} {starts} {at}")


class Records(unittest.TestCase):
    """What the tables and the check refuse. Needs the records."""
    def test_partial(self):
        """A run, a replay or a recorded run that is not there stops the tables before any is written."""
        saved, handed = study.saved, study.centre.saved

        def without(own, gone):
            return lambda *key: None if key == gone else own(*key)
        for module, own, gone in ((study, saved, (64, 20032, "constant")), (study, saved, (64, 20033, None)),
                                  (study.centre, handed, (256, 20033, "supplied", "centred"))):
            with (self.subTest(gone=gone), patch.object(module, "saved", without(own, gone)), patch.object(tables, "write") as write,
                  patch.object(study.fresh, "save") as save):
                try:
                    tables.main()
                    said = "nothing"
                except Exception as error:
                    said = str(error)
                self.assertIn("MISMATCH no whole record", said, f"MISMATCH a partial study without {gone}")
                self.assertFalse(write.called or save.called, f"MISMATCH a file written without {gone}")

    def test_digests(self):
        """A record with another program, or from a commit with other settings, is refused."""
        path = study.path(16, 20031, None)
        own = json.loads(path.read_text())
        self.assertEqual(check.whole(path, own["command"]), own)
        with tempfile.TemporaryDirectory() as folder:
            copy = Path(folder)/"copy.json"
            copy.write_text(json.dumps(dict(own, program="0")))
            with self.assertRaisesRegex(ValueError, "MISMATCH inputs"):
                check.whole(copy, own["command"])
        with patch.object(check.subprocess, "check_output", lambda *_: b"{}"), self.assertRaisesRegex(ValueError, "MISMATCH settings.json since"):
            check.whole(path, own["command"])


class Borrowed(unittest.TestCase):
    """Both scripts work with functions of runs/e2-search. Each reads one stream and its records here, so
    a change of those functions shows."""
    def test_runner(self):
        by = study.fresh.load(study.path(16, 20031, None))["program"]
        for refused in ("learn", "save"):
            patcher = patch.object(study.fresh, refused, side_effect=AssertionError(f"MISMATCH the runner called {refused}"))
            patcher.start()
            self.addCleanup(patcher.stop)
        for form in (None, *study.forms):
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(study.work((16, 20031, form), by), 0, f"MISMATCH the record of {form}")

    def test_check(self):
        rows, *_, looks, _ = check.one((16, 20031))
        self.assertEqual({form for _, form, _ in rows}, {*study.forms, "waiting"}, "MISMATCH rows")
        self.assertGreater(looks, 0, "MISMATCH no look was worked out")


class Commands(unittest.TestCase):
    def test_words(self):
        for n in study.pulls:
            old = study.search.command(n, 1, "first-half", "waiting", study.pulls[n])
            self.assertEqual(study.command(n, 1, None), old, "MISMATCH the recorded command")
            for form in study.forms:
                self.assertEqual(study.command(n, 1, form), [*old, f"test={form}"], "MISMATCH command")
                self.assertEqual(study.command(n, 1, form)[5:-1], check.words(n, "first-half", "waiting"), "MISMATCH words")

    def test_jobs(self):
        self.assertEqual((len(study.jobs("replay")), len(study.jobs("runs"))), (6, 18), "MISMATCH runs")
        self.assertEqual({n for n, *_ in study.jobs("replay")}, {16, 64}, "MISMATCH sizes of the replays")


if __name__ == "__main__":
    unittest.main()
