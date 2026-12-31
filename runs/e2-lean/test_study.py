"""Hand checks of the rule on made-up times, and both scripts on the development streams, whose
records are in runs/e2-pair. No learner runs and nothing is written but a folder that is removed
again. Three streams are read side by side, in about half a minute."""
from concurrent.futures import ProcessPoolExecutor
import copy
from functools import cache
import json
from pathlib import Path
import random
import shutil
import tempfile
import unittest
from unittest import mock

import check
import rule
import study as s
import tables as t

DEVELOPMENT = (20031, 20032, 20033)
BEFORE_ANY = "e711b50101df03325b9b9e21926df2941f86b6a4"


def saved(seed, arm):
    return s.older(seed, arm)[1]


def runs(*parts):
    out = [time for count, time in parts for _ in range(count)]
    return out + [None]*(30 - len(out))


def text(rows, *keys):
    """Rows as they stand in a written table."""
    fields = dict.fromkeys(k for r in rows for k in r)
    out = {}
    for r in rows:
        row = {k: "" if r.get(k) is None else str(r[k]) for k in fields}
        out[tuple(row[k] for k in keys)] = row
    return out


def both(earlier, kept, weeded, fresh, failed=()):
    """The verdict by each script, which must agree. Failed names runs that stopped, by arm and seed."""
    later = {"lean-kept": kept, "lean-weeded": weeded, "lean-fresh": fresh}
    rows = [dict(arm=arm, seed=seed, fine=v, before_fine=None if arm == "lean-fresh" else earlier[seed],
                 failed_at=5 if (arm, seed) in failed else None) for arm, own in later.items() for seed, v in enumerate(own)]
    one = t.verdict(rows)
    two = check.judge({"lean-kept": earlier, "lean-weeded": earlier}, later)
    if {k: one[k] for k in two} != two:
        raise AssertionError(f"MISMATCH two verdicts: {one} {two}")
    return one


ALL, NONE = runs((30, 2)), runs()


class Rule(unittest.TestCase):
    def versus(self, a, b):
        """The weeded arm against its fresh start, and the other way round."""
        out, back = both(ALL, NONE, a, b), both(ALL, NONE, b, a)
        turned = dict(slower="faster", faster="slower")
        word = out["arms"]["lean-weeded"]["against"]["lean-fresh"]
        self.assertEqual(back["arms"]["lean-weeded"]["against"]["lean-fresh"], turned.get(word, word), "MISMATCH rule turned round")
        return word, out["first"]

    def test_lead(self):
        for own, says in ((runs((12, 3), (18, 2)), ("slower", "no")), (runs((11, 3), (19, 2)), ("no clear difference", "yes")),
                          (runs((21, 3), (9, 1)), ("slower", "no")), (runs((20, 3), (9, 1), (1, 2)), ("no clear difference", "yes")),
                          (runs((12, 1), (18, 2)), ("faster", "yes")), (ALL, ("no clear difference", "yes"))):
            self.assertEqual(self.versus(own, ALL), says, "MISMATCH lead")

    def test_half(self):
        for count, recovers, says in ((14, "no", ("no verdict", "no")), (15, "no verdict", ("no verdict", "undecided")),
                                      (16, "yes", ("no clear difference", "yes"))):
            own = runs((count, 2))
            self.assertEqual(both(ALL, NONE, own, own)["arms"]["lean-weeded"]["recovers"], recovers, "MISMATCH half")
            self.assertEqual(self.versus(own, own), says, "MISMATCH half")

    def test_misses(self):
        """Two misses tie. With eighteen of them and twelve other streams the lead is twelve, with
        nineteen it is eleven."""
        self.assertEqual(self.versus(NONE, runs((12, 2))), ("slower", "no"), "MISMATCH misses")
        self.assertEqual(self.versus(NONE, runs((11, 2))), ("no verdict", "no"), "MISMATCH misses")
        self.assertEqual(self.versus(NONE, NONE), ("no verdict", "no"), "MISMATCH misses")
        # A miss is later than the last check.
        self.assertEqual(self.versus(runs((18, 2)), runs((30, 6888000))), ("no clear difference", "yes"), "MISMATCH misses")
        self.assertEqual(self.versus(runs((16, 2)), ALL), ("slower", "no"), "MISMATCH misses")

    def test_answers(self):
        slow, quick, some = runs((30, 3)), runs((30, 1)), runs((15, 2))
        for kept, weeded, fresh, first, second, exit_test in (
                (NONE, quick, ALL, "yes", "yes", "met"), (slow, ALL, ALL, "yes", "yes", "met"), (ALL, ALL, ALL, "yes", "no", "met"),
                (ALL, slow, ALL, "no", "no", "met"), (NONE, NONE, ALL, "no", "does not arise", "met"), (some, some, some, "undecided", "undecided", "not met"),
                (NONE, some, some, "undecided", "undecided", "not met"), (some, runs((14, 2)), some, "no", "does not arise", "met"),
                # Later than the fresh start on 12 streams, but than the weeded arm on 11.
                (runs((12, 3), (18, 2)), runs((1, 3), (29, 2)), ALL, "yes", "not shown", "not met")):
            out = both(ALL, kept, weeded, fresh)
            self.assertEqual((out["first"], out["second"], out["exit_test"]), (first, second, exit_test), "MISMATCH answers")
            self.assertEqual(out["says"], f"{s.settings['says']['first'][first]} {s.settings['says']['second'][second]}", "MISMATCH words")
        self.assertEqual(rule.answers("undecided", "yes", "slower"), ("yes", "undecided"), "MISMATCH answers")

    def test_gate(self):
        for count, first in ((15, "undecided"), (16, "yes")):
            out = both(runs((count, 1)), NONE, ALL, ALL)
            self.assertEqual((out["judged"], out["first"]), (count == 16, first), "MISMATCH gate")
            self.assertEqual("lean-weeded" in out["arms"], count == 16, "MISMATCH a verdict on an arm that is not judged")

    def test_failed(self):
        """A failed run counts as a miss and is named."""
        out = both(ALL, NONE, [None, *ALL[1:]], ALL, failed=[("lean-weeded", 0)])
        self.assertEqual((out["failed"], out["first"]), (["lean-weeded on 0"], "yes"), "MISMATCH failed run")
        self.assertEqual(both(ALL, NONE, runs((15, 2)), ALL, failed=[("lean-weeded", i) for i in range(15, 30)])["first"], "no", "MISMATCH failed runs")
        with self.assertRaisesRegex(ValueError, "MISMATCH number of seeds"):
            both(ALL[1:], NONE[1:], ALL[1:], ALL[1:])

    def test_agree(self):
        rng = random.Random(1)
        for _ in range(2000):
            times = [rng.choice(((None,), (1, 2), (None, 1, 2), (2, 3), (1, 2, 2, 2))) for _ in range(4)]
            both(*([rng.choice(own) for _ in range(30)] for own in times))

    def test_numbers(self):
        self.assertEqual([t.q3.rule[k] for k in ("seeds", "most", "lead", "grid")], [30, 15, 12, "fine"], "MISMATCH numbers of the rule")
        self.assertEqual(s.seeds("series"), list(check.seeds), "MISMATCH seeds")
        s.check_commands()
        self.assertEqual({arm: s.command(1, arm)[5:] for arm in s.arms}, check.expected(64, s.settings, "series"), "MISMATCH commands")


def stopped(r, at):
    """A run whose numbers stopped being finite at this step of the learner."""
    r = copy.deepcopy(r)
    r.update(failed=at, T=None, fine=None, final=None)
    if r["before"] and at < s.before:
        r["before"].update(failed=at, T=None, fine=None, final=None)
    return r


def developed(folder, seed):
    """All that check.py does with one development stream, and what it refuses."""
    check.change.root = Path(folder)
    settings, pin = s.settings, check.fresh.pins(Path("reference/expected.txt").read_text())[64]
    _, _, rows, _, commits, *_ = check.one(("series", 64, seed, settings, pin))
    if commits != {"c", "s"}:
        raise ValueError("MISMATCH the commit of a stream's record")
    if seed != DEVELOPMENT[0]:
        return rows, None, []
    data, _ = s.make(seed)
    split, records = s.before + 1, {arm: saved(seed, arm) for arm in s.arms}
    places = records["lean-kept"]["places"]
    names, pulls = check.change.layout(64, places), dict(kept=check.change.Pulls(64, data), fresh=check.change.Pulls(64, data[split:]))
    own = lambda arm, r: check.read(64, settings["arms"][arm], r, pin, data, places, names, pulls["fresh" if arm == "lean-fresh" else "kept"])
    failed = [own(arm, stopped(records[arm], at)) for arm, at in (("lean-weeded", split + 1000), ("lean-kept", 1000), ("lean-fresh", 1000))]

    def refused(change, audit=False):
        r = copy.deepcopy(records["lean-weeded"])
        change(r)
        try:
            check.change.audit(r, settings["arms"]["lean-weeded"], pulls, s.before) if audit else own("lean-weeded", r)
        except ValueError as error:
            return "MISMATCH" in str(error)
        return False
    stale = lambda r: next(v for v in r["removals"] if v[3] is None)
    refusals = [refused(lambda r: r["means"].pop()), refused(lambda r: r["folds"].pop()), refused(lambda r: r.update(fine=1000)),
                refused(lambda r: r.update(head_auxiliary=r["head_auxiliary"] + 1)), refused(lambda r: stale(r).__setitem__(0, stale(r)[0] + 1), True)]
    return rows, failed, refusals


class Development(unittest.TestCase):
    def test_scripts(self):
        """The runner keeps the streams and runs, with the saved results in place of learners. The
        tables read what it kept, and the check reads both."""
        by_command = {json.dumps(s.command(seed, arm)): saved(seed, arm) for seed in DEVELOPMENT for arm in s.arms}
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder).resolve()
            shutil.copytree(s.root / "replay", folder / "replay")
            (folder / "series").mkdir()
            made_by = json.loads((folder / "replay/64-20031/lean-kept.json").read_text())["program"]
            with mock.patch.multiple(s, root=folder, make=cache(s.make), seeds=lambda phase: [20031] if phase == "replay" else list(DEVELOPMENT)), mock.patch.multiple(
                    s.fresh, learn=lambda own, data: by_command[json.dumps(own)], program=lambda: made_by, commit="c", compiler="o", create=True):
                with self.assertRaisesRegex(ValueError, "MISMATCH no record of the stream"):
                    s.work("series", (20031, "lean-kept"), made_by)
                with self.assertRaisesRegex(ValueError, "MISMATCH this program has no replay"):
                    s.replayed("another program")
                with mock.patch.object(s.fresh, "commit", "s"):
                    for seed in DEVELOPMENT:
                        s.stream(seed, made_by)
                jobs = [(seed, arm) for seed in DEVELOPMENT for arm in s.arms]
                self.assertTrue(all(s.work("series", job, made_by) for job in jobs), "MISMATCH a new run")
                self.assertEqual(s.work("series", jobs[0], made_by), 0, "MISMATCH a run that is there")
                results, commits = t.collect()
                self.assertEqual((len(results), commits), (9, {"c", "s"}), "MISMATCH runs")
                built = t.build(results)
                for name, own in built.items():
                    t.write(name, own)
                s.path("series", 20032, "lean-fresh").unlink()
                with self.assertRaisesRegex(ValueError, "MISMATCH runs of 20032"):
                    t.collect()
                s.work("series", (20032, "lean-fresh"), made_by)
            with mock.patch.object(check.fresh, "root", folder):
                written = [check.fresh.rows(f"{name}.csv", *keys) for name, keys in check.tables]
            with ProcessPoolExecutor(max_workers=3) as pool:
                read = list(pool.map(developed, [folder]*3, DEVELOPMENT))
        rows = {arm: [own[0][arm] for own in read] for arm in s.arms}
        check.compare(s.settings, rows, written, DEVELOPMENT)
        with self.assertRaisesRegex(ValueError, "MISMATCH rows"):
            check.compare(s.settings, rows, written, [seed + 1 for seed in DEVELOPMENT])
        for table, column in ((0, "coin_new"), (1, "missed_convention"), (2, "earlier")):
            altered = copy.deepcopy(written)
            row = next(r for r in altered[table].values() if r[column])
            row[column] = str(float(row[column]) + 1)
            with self.assertRaisesRegex(ValueError, "MISMATCH", msg=f"MISMATCH accepted {column}"):
                check.compare(s.settings, rows, altered, DEVELOPMENT)
        self.assertEqual(read[0][2], [True]*5, "MISMATCH accepted an altered record")
        # Failed runs leave only their arrivals, in both scripts, and then a table without means.
        for own, (arm, at) in zip(read[0][1], (("lean-weeded", s.before + 1001), ("lean-kept", 1000), ("lean-fresh", 1000))):
            row = t.q3.seed_row(64, 20031, arm, stopped(saved(20031, arm), at))
            check.fresh.compare(text([row], "seed")["20031",], own, f"failed {arm}")
            self.assertIsNone(row["fine"])
            two = [row, *(r for r in built["seeds"] if r["arm"] == arm and r["seed"] != 20031)]
            check.fresh.compare(text([t.q3.summarise(two)], "arm")[arm,], check.change.total_row(arm, s.arms[arm], [own, *rows[arm][1:]]), arm)

    def test_folder(self):
        """A seed's folder that is a link is refused before anything is read or written there."""
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder).resolve()
            (folder / "elsewhere").mkdir()
            (folder / "series").mkdir()
            (folder / "series/64-20031").symlink_to(folder / "elsewhere")
            with mock.patch.multiple(s, root=folder, make=lambda seed: (b"", "")), self.assertRaises((ValueError, OSError)) as caught:
                s.work("series", (20031, "lean-kept"), "p")
        self.assertNotIn("no record", str(caught.exception), "MISMATCH a linked folder was read")

    def test_frozen(self):
        """A commit that has none of the files that decide is refused."""
        self.assertEqual([*map(str, check.decisive)], [*t.decisive], "MISMATCH files that decide")
        self.assertIn("runs/e2-change/settings.json", t.decisive, "MISMATCH the numbers of the rule")
        for script in (t, check):
            script.frozen([])
            with self.assertRaisesRegex(ValueError, "MISMATCH .*settings.json"):
                script.frozen([BEFORE_ANY])
        # That commit has the two files of e2-change as they are, so an edit there is planted.
        for path in ("runs/e2-change/tables.py", "runs/e2-change/settings.json"):
            with mock.patch.object(check, "decisive", [Path(path)]):
                check.frozen([BEFORE_ANY])
                with mock.patch.object(Path, "read_bytes", lambda own: b"edited"), self.assertRaisesRegex(
                        ValueError, f"MISMATCH {path} at .*The records of runs/e2-lean are frozen", msg=f"MISMATCH an edit of {path}"):
                    check.frozen([BEFORE_ANY])

    def test_acceptable(self):
        r = saved(20031, "lean-weeded")
        good = r["stream_digest"], r["places"], "kept"
        s.acceptable(r, *good)
        s.acceptable(stopped(r, 1000), *good)
        for change, own in ((dict(failed=7), good), (dict(final=[0]), good), (dict(before=None), good), ({}, ("x", *good[1:])), ({}, (good[0], [], "kept"))):
            with self.assertRaisesRegex(ValueError, "MISMATCH", msg=f"MISMATCH accepted {change}"):
                s.acceptable({**r, **change}, *own)


if __name__ == "__main__":
    unittest.main()
