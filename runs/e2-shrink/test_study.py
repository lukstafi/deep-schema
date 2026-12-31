"""Exact fixtures, and one short stream for the settings of the program. Nothing is written but in memory.
Run it with python3 -B from the root of the checkout, after a build."""
import contextlib
import io
import json
from math import inf, log, nextafter
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import check
import rule
import study
import tables

settings = study.settings


def rows(errors, **own):
    return [dict(dict(seed=seed, check_D=e, T=64, fine=40, D=1., second_half=1.), **{k: v[i] if isinstance(v, list) else v for k, v in own.items()})
            for i, (seed, e) in enumerate(zip(study.seeds, errors))]


class Cause(unittest.TestCase):
    def says(self, new, old=(1., 1., 1.)):
        mine, theirs = rule.cause(settings["cause"], rows(new), rows(old)), check.answer([a/b for a, b in zip(new, old)])
        self.assertTrue(check.close(mine, theirs), f"MISMATCH the two scripts on {new}")
        return mine["says"]

    def test_thresholds(self):
        for figure, says in ((.5, "holds"), (1.1, "holds"), (nextafter(1.1, inf), "half"), (1.28, "half"), (nextafter(1.28, inf), "wrong or small"), (1.63, "wrong or small")):
            # The mean of one ratio is that ratio without rounding.
            with patch.dict(rule.cause.__globals__, ratio=lambda *_: figure):
                self.assertEqual(rule.cause(settings["cause"], rows([1.]*3), rows([1.]*3))["says"], says, f"MISMATCH {figure}")
        self.assertEqual([self.says([v]*3) for v in (1.09, 1.11, 1.27, 1.29)], ["holds", "half", "half", "wrong or small"], "MISMATCH beside a threshold")

    def test_geometric(self):
        # The plain mean of these ratios is 1.25, which would be half.
        self.assertEqual(self.says([.5, 1.25, 2.]), "holds", "MISMATCH geometric")
        # The sum of the errors goes up by a quarter, and the ratios have a mean of 1.09.
        self.assertEqual(self.says([1., 10., 130.], [1., 10., 100.]), "holds", "MISMATCH paired")

    def test_today(self):
        """The recorded learner with early items has the figure that the rule names, and does not pass."""
        own = [[study.figures(256, s, study.recorded(256, s, arm)) for s in study.seeds] for arm in ("own-constant", "waiting")]
        said = rule.cause(settings["cause"], *own)
        self.assertEqual((round(said["figure"], 4), said["says"]), (1.6316, "wrong or small"), "MISMATCH the recorded figure")

    def test_other_seeds(self):
        with self.assertRaisesRegex(ValueError, "MISMATCH seeds"):
            rule.cause(settings["cause"], rows([1., 1., 1.])[:2], rows([1., 1., 1.]))


class Trial(unittest.TestCase):
    def chosen(self, **changed):
        """The number of `hold`, with changes to an arm at a size as arm_size."""
        own = {arm: {n: rows([{"hold-50": .8, "hold-100": .7}.get(arm, 1.)]*3) for n in (16, 64, 256)} for arm in settings["trial"]["arms"]}
        for key, new in changed.items():
            _, c, n = key.split("_")
            own[f"hold-{c}"][int(n)] = rows([1.]*3, **new)
        mine = rule.number(settings["trial"], "hold", own)
        flat = {(n, r["seed"], arm): r for arm, sizes in own.items() for n, runs in sizes.items() for r in runs}
        self.assertTrue(check.close(mine, check.number("hold", flat)), f"MISMATCH the two scripts on {changed}")
        return mine["number"]

    def test_number(self):
        self.assertEqual(self.chosen(), 100, "MISMATCH the smaller error")
        for new in (dict(D=1.2), dict(second_half=1.2), dict(fine=50), dict(T=128), dict(T=[64, 64, None]), dict(fine=[40, 50, 50])):
            for n in (16, 64):
                self.assertEqual(self.chosen(**{f"h_100_{n}": new}), 50, f"MISMATCH {new} at {n}")
        self.assertEqual(self.chosen(h_100_16=dict(D=1.09, fine=30)), 100, "MISMATCH within a tenth")
        self.assertEqual(self.chosen(h_100_16=dict(D=1.2), h_50_64=dict(D=1.2)), 64, "MISMATCH neither")


class Winner(unittest.TestCase):
    def test_choice(self):
        for hold, length, passed, wins in (
                (dict(fine=30), {}, ["hold", "length"], "hold"), ({}, dict(fine=30), ["hold", "length"], "length"), ({}, dict(fine=30), ["hold"], "hold"),
                (dict(e=1.1), {}, ["hold", "length"], "length"), ({}, dict(e=1.1), ["hold", "length"], "hold"), ({}, {}, ["hold", "length"], "hold"), ({}, {}, [], None)):
            own = {kind: rows([v.pop("e", 1.)]*3, **v) for kind, v in (("hold", dict(hold)), ("length", dict(length)))}
            self.assertEqual(rule.winner(own, passed), wins, f"MISMATCH {hold} {length} {passed}")


class Rates(unittest.TestCase):
    """The learning rates added up, by hand. At 16 drawers a handle has 1,000 labels after 32,000 pulls."""
    def test_sum(self):
        owner = study.fresh.found.owners(16)
        a, b = (next(h for h in range(32) if owner[h] == cause) for cause in (2, 3))
        r = dict(items=[dict(host=a, looked=0)], growth=dict(events=[[0, a]]), blocks=[[at, 0, 0, 0, 0, 0, [0]*10] for at in (32000, 96000)])
        two = dict(r, items=[*r["items"], dict(host=b, looked=0)], growth=dict(events=[[0, a], [0, b]]))
        late = dict(r, items=[dict(host=a, looked=16000)])
        for own, added, hold, sums in (
                (r, [], 0, (100*log(2), 100*log(4))), (r, [32000], 0, (100*log(2), 100*log(2) + 100*log(3))), (r, [], 1000, (100, 100 + 100*log(3))),
                (r, [], 500, (50 + 100*log(1.5), 50 + 100*log(3.5))), (two, [], 500, (100, 100 + 100*log(3))), (r, [32000], 1000, (100, 200 + 100*log(2))),
                # An item that can be read only within the hold.
                (late, [], 1000, (50, 50 + 100*log(3)))):
            for at, expected in zip((32000, 96000), sums):
                for value in (tables.rates(16, own, at, added, hold), check.curve(16, own, added, hold, True)[at]["rates"]):
                    self.assertAlmostEqual(value, expected, 9, f"MISMATCH rates {added} {hold} {at}")
        for n, seed, arm in ((16, 20031, "constant"), (256, 20032, "own-constant")):
            own, at = study.recorded(n, seed, arm), 64000*n
            self.assertAlmostEqual(tables.rates(n, own, at), tables.constant.rates(n, own, at), 9, "MISMATCH the rates of runs/e2-constant")


class Commands(unittest.TestCase):
    def test_step(self):
        for seed, counts in ((20031, (65, 87, 23, 129)), (20032, (67, 85, 22, 130)), (20033, (59, 85, 21, 123))):
            own, there = {e[0] for e in study.recorded(256, seed, "own-constant")["growth"]["events"]}, study.copied(seed)
            self.assertEqual((len(own), len(there), len(own & {*there}), len(own | {*there})), counts, f"MISMATCH starts of {seed}")
            self.assertEqual(study.command("cause", 256, seed, "restarted"), [*study.constant.command(256, seed, "own-constant"), "restarts=" + ",".join(map(str, check.copied(seed)))])

    def test_trial(self):
        for n in study.pulls:
            old, own = study.centre.command(n, 1, "supplied", "centred", study.pulls[n]), study.command("trial", n, 1, "hold-50")
            self.assertEqual([(a, b) for a, b in zip(old, own) if a != b], [("heads=restart", "heads=look")], "MISMATCH words")
            self.assertEqual(own[len(old):], ["shrink=hold:50"], "MISMATCH the word of an arm")
        self.assertEqual(settings["trial"]["arms"], check.trial, "MISMATCH the arms in check.py")
        self.assertEqual([len(study.jobs(phase)) for phase in settings["phases"]], [3, 45, 18], "MISMATCH runs")

    def test_gate(self):
        """Only the runs of the step alone run without a condition."""
        self.assertIsNone(study.owed("cause"))
        for said, phase, blocked in ((None, "trial", True), (dict(says="half"), "trial", True), (dict(says="holds"), "trial", False), (dict(says="half"), "rules", True)):
            with patch.object(study, "cause", lambda: said):
                self.assertEqual(study.owed(phase) is not None, blocked, f"MISMATCH {phase} after {said}")
        chosen = {kind: dict(number=c) for kind, c in (("hold", 50), ("length", 250))}
        for c, blocked in ((50, False), (100, True)):
            forms = dict(forms=dict(hold=dict(words=[f"shrink=hold:{c}"]), length=dict(words=["shrink=length:250"])))
            with patch.object(study, "cause", lambda: dict(says="holds")), patch.object(study, "numbers", lambda: chosen), patch.object(study, "rules", forms):
                self.assertEqual(study.owed("rules") is not None, blocked, f"MISMATCH rules.json with {c}")


class Items(unittest.TestCase):
    def test_refused(self):
        """A run with other items, or with other errors before the first added start, is refused."""
        old = study.recorded(256, 20031, "own-constant")
        self.assertIsNone(study.same_items("cause", 20031, 256, old))
        events, (first, *rest) = old["growth"]["events"], old["blocks"]
        for name, own in (("admission", dict(growth=dict(old["growth"], events=[[events[0][0] + 1000, *events[0][1:]], *events[1:]]))),
                          ("error of an item", dict(blocks=[*old["blocks"][:-1], [*old["blocks"][-1][:7], []]])),
                          ("early error", dict(blocks=[[first[0], first[1] + 1e-9, *first[2:]], *rest])), ("counters", dict(waiting_counters=0))):
            with self.assertRaisesRegex(ValueError, "MISMATCH the", msg=f"MISMATCH accepted another {name}"):
                study.same_items("cause", 20031, 256, dict(old, **own))


class Records(unittest.TestCase):
    """What the tables and the check refuse. Needs the records."""
    def test_partial(self):
        """A run that is not there stops the tables before any is written, but a study may end after the step alone."""
        saved = study.saved

        def told(gone, says="holds"):
            with (patch.object(study, "saved", lambda *job: None if gone(job) else saved(*job)), patch.object(tables, "write") as write,
                  patch.object(study.fresh, "save") as save, contextlib.redirect_stdout(io.StringIO()) as text):
                if says != "holds":
                    study.settings["cause"].update(holds=0, half=0)
                try:
                    tables.main()
                    said = text.getvalue()
                except ValueError as error:
                    said = str(error)
                finally:
                    study.settings["cause"].update(holds=1.1, half=1.28)
                return said, [call.args[0] for call in write.call_args_list], save.called
        for gone in (("cause", 256, 20032, "restarted"), ("trial", 16, 20033, "none"), ("rules", 64, 20031, "hold")):
            said, *wrote = told(lambda job: job == gone)
            self.assertRegex(said, "MISMATCH .* runs of", f"MISMATCH a study without {gone}")
            self.assertEqual(wrote, [[], False], f"MISMATCH a file written without {gone}")
        self.assertIn("MISMATCH runs of trial", told(lambda job: False, "small")[0], "MISMATCH a trial after the study had ended")
        said, *wrote = told(lambda job: job[0] != "cause", "small")
        self.assertEqual((wrote, "NOT WHOLE" in said), ([["seeds", "curves", "starts"], True], False), "MISMATCH a study that ends after the step alone")
        with patch.object(study, "rules", None):
            said, *wrote = told(lambda job: False)
        self.assertEqual(("without rules.json" in said, wrote), (True, [[], False]), "MISMATCH runs of a rule without rules.json")
        said, *_ = told(lambda job: job[0] == "rules")
        self.assertTrue("NOT WHOLE" in said and '"choice": null' in said, "MISMATCH a study that is not whole")

    def test_digests(self):
        """A record of another program, or from a commit with other rules, is refused."""
        path = study.path("rules", 16, 20031, "hold")
        own = json.loads(path.read_text())
        self.assertEqual(check.whole(path, own["command"], True), own)
        with tempfile.TemporaryDirectory() as folder:
            copy = Path(folder)/"copy.json"
            copy.write_text(json.dumps(dict(own, program="0")))
            with self.assertRaisesRegex(ValueError, "MISMATCH inputs"):
                check.whole(copy, own["command"])
        real = check.then
        with patch.object(check, "then", lambda commit, name: b"" if name.endswith("rules.json") else real(commit, name)), self.assertRaisesRegex(ValueError, "MISMATCH .*rules.json since"):
            check.whole(path, own["command"], True)
        job = "trial", 16, 20031, "none"
        with patch.object(tables.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, b"")), self.assertRaisesRegex(ValueError, "MISMATCH runs/e2-shrink/settings.json at"):
            tables.frozen("trial", [job])

    def test_kept(self):
        """The runner keeps whole records of its program and learns nothing again."""
        by = study.fresh.load(study.path("rules", 16, 20031, "hold"))["program"]
        with patch.object(study.fresh, "learn", side_effect=AssertionError("MISMATCH learned again")), patch.object(study.fresh, "save", side_effect=AssertionError("MISMATCH saved again")):
            for job in (("rules", 16, 20031, "hold"), ("trial", 16, 20031, "length-350")):
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(study.work(job, by), 0, f"MISMATCH the record of {job}")

    def test_check(self):
        """A recorded stream through the functions that check.py borrows, and one with an item that was changed."""
        job = 16, 20031, dict(hold=50, length=250)
        rows, _, tried, *_, looks = check.one(job)
        self.assertEqual(({arm for _, arm, _ in rows}, len(tried)), ({"waiting", "constant", "hold", "length"}, 5), "MISMATCH rows")
        self.assertGreater(looks, 0, "MISMATCH no look was worked out")
        real = check.recorded

        def moved(*key):
            r = real(*key)
            r["growth"]["events"][0][0] += 1000
            return r
        with patch.object(check, "recorded", moved), self.assertRaisesRegex(ValueError, "MISMATCH items of hold"):
            check.one(job)


class Program(unittest.TestCase):
    """The settings of the program on one short stream at 16 drawers, where items come from about 33,000 pulls on."""
    steps = 90000

    @classmethod
    def setUpClass(cls):
        cls.data = subprocess.check_output([check.generator, "--generate", "16", "4", "20031", str(cls.steps)])
        cls.base = [w if i != 4 else str(cls.steps) for i, w in enumerate(study.constant.command(16, 20031, "constant"))]
        cls.old = cls.run_with()

    @classmethod
    def run_with(cls, *words, base=None):
        r = study.fresh.learn([*(base or cls.base), *words], cls.data)
        return {k: v for k, v in r.items() if k not in ("processor_seconds", "steps_per_second", "peak_heap_bytes")}

    def test_added_start(self):
        own = sorted({e[0] for e in self.old["growth"]["events"]})
        self.assertGreater(len(own), 1, "MISMATCH a stream without items")
        self.assertEqual(self.run_with("restarts=" + ",".join(map(str, own))), self.old, "MISMATCH starts at the run's own admissions")
        at = own[-1] + 20500
        new = self.run_with(f"restarts={own[0]},{at}")
        self.assertEqual(study.centre.made(new), study.centre.made(self.old), "MISMATCH the items after an added start")
        self.assertEqual([b[0] for b in new["after"]], [b[0] for b in self.old["after"]], "MISMATCH the blocks after an admission")
        early, late = ([[b for b in r["blocks"] if (b[0] + 10000 <= at) == before and (before or b[0] >= at)] for r in (new, self.old)] for before in (True, False))
        self.assertEqual(*early, "MISMATCH errors before the added start")
        self.assertTrue(late[0] and all(a[1] > b[1] for a, b in zip(*late)), "MISMATCH no added noise after the added start")

    def test_shrink(self):
        self.assertEqual(self.run_with("shrink=hold:0"), self.old, "MISMATCH a hold of no labels")
        for word in ("shrink=hold:100", "shrink=length:250"):
            new = self.run_with(word)
            self.assertEqual(study.centre.made(new), study.centre.made(self.old), f"MISMATCH the items with {word}")
            self.assertNotEqual(new["blocks"], self.old["blocks"], f"MISMATCH {word} changes nothing")
        # A hold depends on the number of items, and six items have six times the labels of one.
        self.assertNotEqual(self.run_with("shrink=hold:100"), self.run_with("shrink=hold:600"), "MISMATCH two holds")

    def test_refused(self):
        def takes(*words, base=None):
            return subprocess.run([*(base or self.base), *words], input=self.data, capture_output=True).returncode == 0
        for words in (["restarts=5,5"], ["restarts=6,5"], ["restarts=0"], ["restarts="], [f"restarts={self.steps + 1}"], ["restarts=5", "shrink=hold:5"], ["shrink=hold"],
                      ["shrink=length:0"], ["shrink=hold:-1"], ["shrink=other:5"], ["shrink=hold:5", "shrink=hold:5"]):
            self.assertFalse(takes(*words), f"MISMATCH accepted {words}")
        for word, instead in (("step=centred", ["shrink=hold:5"]), ("heads=restart", ["restarts=5"])):
            base = [w for w in self.base if w != word]
            self.assertTrue(takes(base=base), f"MISMATCH refused a command without {word}")
            self.assertFalse(takes(*instead, base=base), f"MISMATCH accepted {instead} without {word}")

    def test_change(self):
        """A command in a world that changes, on its own stream, runs until it has one of the new settings."""
        half = 20000
        words = ("test=", "after=", "evidence=", "watch=")
        base = [w if i != 4 else str(half) for i, w in enumerate(self.base) if not w.startswith(words)] + [f"change={half}:kept"]
        data = subprocess.check_output([check.generator, "--generate-change", "16", "4", "20031", str(half), str(half)])

        def takes(*more):
            return subprocess.run([*base, *more], input=data, capture_output=True).returncode == 0
        self.assertTrue(takes(), "MISMATCH refused a world that changes")
        for word in ("restarts=5", "shrink=hold:50", "shrink=length:250"):
            self.assertFalse(takes(word), f"MISMATCH accepted {word} in a world that changes")


if __name__ == "__main__":
    unittest.main()
