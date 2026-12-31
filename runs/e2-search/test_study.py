"""Exact fixtures only. Learners run on one short stream to compare one command with another and to
see which commands are refused, never to judge an error. Nothing is written."""
from concurrent.futures import ThreadPoolExecutor
import contextlib
import hashlib
import io
import subprocess
import unittest
from unittest.mock import patch

import check
import rule
import study
import tables

setting = study.settings["rule"]


def rows(**own):
    """Three streams that hold every condition as well as the record does, but for what is given."""
    base = dict(not_ready=0, coin_items=0, wrongly_removed=0, copies_made=4, all_ready_at=800, T=64, fine=50, D=1., second_half=1., check_D=1.)
    return [dict(base, seed=seed, **{k: v[i] if isinstance(v, list) else v for k, v in own.items()}) for i, seed in enumerate(study.seeds)]


class Rule(unittest.TestCase):
    def test_both_scripts(self):
        old = rows(all_ready_at=1000)
        for n, own, fails in (
                (64, {}, []), (16, dict(all_ready_at=1000), []), (64, dict(all_ready_at=1000), ["ready"]), (256, dict(all_ready_at=1000), ["ready"]),
                (256, dict(all_ready_at=999), []), (64, dict(all_ready_at=[800, None, 800], not_ready=[0, 1, 0]), ["not_ready", "ready"]),
                (64, dict(coin_items=[0, 0, 1]), ["coin_items"]), (64, dict(wrongly_removed=[1, 0, 0]), ["wrongly_removed"]),
                (64, dict(copies_made=[0, 0, 12]), []), (64, dict(copies_made=[0, 0, 13]), ["copies_made"]),
                (64, dict(T=[64, 64, None]), ["T"]), (64, dict(fine=[50, 51, 51]), ["fine"]), (64, dict(fine=[50, 50, 99]), []),
                (64, dict(D=1.2), ["D"]), (256, dict(D=None, second_half=None), []), (256, dict(check_D=1.2), ["check_D"]),
                (16, dict(second_half=[1.3, 1.3, .7]), [])):
            for judge in (lambda n, a, b: rule.judge(setting, n, a, b), check.judge):
                self.assertEqual(judge(n, rows(**own), old)["fails"], fails, f"MISMATCH {n} {own}")

    def test_a_record_that_misses(self):
        """An arrival cannot be later than a miss, and one arrival more is no loss."""
        old = rows(T=[None, None, 64], fine=[50, None, 50], all_ready_at=1000)
        for judge in (lambda n, a, b: rule.judge(setting, n, a, b), check.judge):
            self.assertEqual(judge(256, rows(T=[None, 64, 128]), old)["fails"], [], "MISMATCH a miss in the record")
            self.assertEqual(judge(256, rows(T=None), old)["fails"], ["T"], "MISMATCH an arrival less")

    def test_other_seeds(self):
        with self.assertRaisesRegex(ValueError, "MISMATCH seeds"):
            rule.judge(setting, 16, rows()[:2], rows())


def run(events, looks, removals=()):
    """A made-up run at 16 drawers: admissions by step and handle, and the looks of what stays."""
    blocks = [[at, .01 if at in (1000, 4000) else .001, 0, 0, 0, 0, [.5]*10, []] for at in (1000, 1189, 2000, 4000, 8000, 16000)]
    items = [dict(host=host, looked=at, true=[host], selected=[host, 9]) for host, at in looks]
    return dict(head_updates=40000, blocks=blocks, items=items, removals=list(removals), final=[30000, .002], selection=.003, T=8000, fine=8000,
                growth=dict(events=[[at, host, 0, .2, None] for at, host in events], asked=len(events), refused=0, requests_by_host=[len(events)], refusals_by_host=[0]),
                test_initial=2*16*(7*2*16 + 3), processor_seconds=1.)


class Counts(unittest.TestCase):
    owner = study.fresh.found.owners(16)

    def handles(self, cause):
        return [a for a in range(32) if self.owner[a] == cause]

    def both(self, r, end):
        own = tables.row(16, 20031, "first-half", "waiting", r, end)
        self.assertEqual({k: v for k, v in own.items() if k not in tables.keys}, check.figures(16, r, end), f"MISMATCH two counts to {end}")
        return own

    def test_copies_and_cut(self):
        (a, b, c), (d, e) = self.handles(0)[:3], self.handles(2)
        coin = [a for a in range(32) if self.owner[a] >= 6][:2]
        # b comes while a watches and goes at its look. c comes after the look and stays.
        r = run([(1000, a), (1000, d), (2000, b), (5000, c), (6000, coin[0]), (20000, coin[1])], [(a, 3000), (d, 4000), (c, 7000), (coin[0], 8000)],
                [[3000, b, 2000, a], [21000, coin[1], 20000, coin[0]]])
        own = self.both(r, 40000)
        self.assertEqual((own["made"], own["copies_made"], own["copies_before_look"], own["copies_after_look"]), (6, 2, 1, 1), "MISMATCH copies")
        self.assertEqual((own["coin_items"], own["wrongly_removed"], own["most_items"], own["items"]), (2, 1, 5, 4), "MISMATCH a coin, or places in use")
        self.assertEqual((own["missed"], own["all_ready_at"], own["fine"], own["T"]), (4, None, 8000, 8000), "MISMATCH causes or a relapse")
        cut = self.both(r, 14000)
        self.assertEqual((cut["made"], cut["most_items"], cut["check"], cut["fine"], cut["T"]), (5, 4, 4000, None, None), "MISMATCH a cut")
        self.assertIsNone(cut["D"], "MISMATCH the end of a run that was cut")
        self.assertEqual(self.both(r, 18000)["fine"], 8000, "MISMATCH a block that just fits")

    def test_late_look(self):
        r = run([(1000, a) for a in (self.handles(c)[0] for c in range(6))], [(self.handles(c)[0], 2000 + c) for c in range(5)] + [(self.handles(5)[0], None)])
        own = self.both(r, 40000)
        self.assertEqual((own["missed"], own["not_ready"], own["all_made_at"], own["all_ready_at"]), (0, 1, 1000, None), "MISMATCH an item that never looked")

    def test_no_item(self):
        own = self.both(run([], []), 40000)
        self.assertEqual((own["made"], own["most_items"], own["missed"], own["gap"]), (0, 0, 6, None), "MISMATCH a run without items")


class Parts(unittest.TestCase):
    """A run of some seeds or forms only."""
    def test_recorded_rows(self):
        there, saved = (16, 20032, "first-half", "waiting", study.pulls[16]), study.saved
        with patch.object(study, "saved", lambda *key: saved(*key) if key == there else None):
            own = set(tables.collect())
        self.assertEqual(own, {there} | {(16, seed, "first-half", "recorded", study.pulls[16]) for seed in study.seeds}, "MISMATCH rows of one run")
        self.assertEqual(own, {there} | set(check.beside([there])), "MISMATCH the check has other rows")

    def test_receipts(self):
        """Every receipt names its stream, and another one is refused."""
        names = [p.name.split("-")[:2] for p in (check.root / "replay").iterdir()]
        digests = {tuple(map(int, name)): study.fresh.load(check.root / "replay" / f"{'-'.join(name)}-first-half.json")["sha256"] for name in names}
        program = study.fresh.load(check.root / "replay" / "16-20031-first-half.json")["program"]
        self.assertEqual(check.replays(program, digests), 14)
        with self.assertRaisesRegex(ValueError, "MISMATCH stream of the receipt"):
            check.replays(program, digests | {(64, 20033): digests[64, 20032]})
        # Replays may be there before any form has run on their stream, so before its folder.
        some = {key: sha for key, sha in digests.items() if key not in ((256, 20031), (16, 20032))}
        self.assertEqual(check.completed(some), digests, "MISMATCH streams of the replays alone")


class Streams(unittest.TestCase):
    """A stream is made once however many runs read it. Needs a build. The records name the program
    that made them, so the one built here takes its name. No learner runs, and a record that is not whole is an
    error here and is not written again."""
    def phase(self, phase, spoilt=False):
        real, made = subprocess.check_output, []
        by = study.fresh.load(study.path(16, 20031, "first-half", "chosen", study.pulls[16]))["program"]

        def output(command, **options):
            out = real(command, **options)
            if "--generate" not in command:
                return out
            made.append(command)
            return out[:-1] + bytes([out[-1] ^ 1]) if spoilt else out

        words = ["study.py", "--phase", phase, "--drawers", "16", "--workers", "3"]
        with patch.object(subprocess, "check_output", output), patch.object(study.fresh, "program", lambda: by), \
                patch.object(study.fresh, "git", lambda *_: ""), patch.object(study.fresh, "learn", side_effect=AssertionError("MISMATCH a learner ran")), \
                patch.object(study.fresh, "save", side_effect=AssertionError("MISMATCH a record was written")), \
                patch("sys.argv", words), contextlib.redirect_stdout(io.StringIO()) as said:
            study.main()
        return len(made), said.getvalue().splitlines()[-1].split(",")[:2]

    def test_once(self):
        self.assertEqual(self.phase("small"), (3, ["18 runs whole", " 0 new"]), "MISMATCH streams made for the forms")
        self.assertEqual(self.phase("replay"), (3, ["6 runs whole", " 0 new"]), "MISMATCH streams made for the replays")

    def test_lost_receipt(self):
        """The receipt of a stream is missing. The phase breaks and writes none in this checkout."""
        load = study.fresh.load
        with patch.object(study.fresh, "load", lambda path: None if path == study.root / "16-20032/stream.json" else load(path)):
            with self.assertRaisesRegex(ValueError, "MISMATCH 1 of 3 jobs broke"):
                self.phase("small")

    def test_another_stream(self):
        for phase in ("small", "replay"):
            with self.assertRaisesRegex(ValueError, "MISMATCH 3 of 3 jobs broke", msg=f"MISMATCH accepted another stream in {phase}"):
                self.phase(phase, spoilt=True)

    def test_new_run(self):
        """A run that is not there gets the pulls whose digests the others are held against."""
        job, given = (16, 20031, "first-half", "chosen", study.pulls[16]), []
        old = study.saved(*job)
        sha, md5 = study.digests((*job[:2], job[4]), None, False)

        def keep(phase, path, made_by, command, own, produce, valid):
            result = produce()
            valid(result)
            return result, True
        with patch.object(study.fresh, "learn", lambda command, data: given.append(data) or old), patch.object(study.fresh, "keep", keep), \
                contextlib.redirect_stdout(io.StringIO()):
            study.work(job, "p", sha, md5)
            with self.assertRaisesRegex(ValueError, "MISMATCH an unfinished run or another stream"):
                study.work(job, "p", sha, "0")
        self.assertEqual([hashlib.sha256(data).hexdigest() for data in given], [sha]*2, "MISMATCH the pulls of a new run")

    def test_looks(self):
        """The check works out a look once for all runs that share it, by handle and first pull."""
        asked = []

        def rebuild(data, item, *rule):
            asked.append((item["host"], item["born"]))
            return dict(looked=5, selected=[item["host"]], watched=7, trained=7)
        known = {}
        with patch.dict(check.look, rebuild=rebuild):
            for form, born in (("waiting", 6), ("window", 8), ("chosen", 6), ("chosen", 8), ("chosen", 6)):
                own = check.watched(bytes(10), 16, dict(host=3, born=born), form, known)
                self.assertEqual((own["looked"], own["selected"]), (5 if form == "chosen" else born, [3]), "MISMATCH a look")
        self.assertEqual(asked, [(3, 0), (3, 6), (3, 8)], "MISMATCH looks that were worked out")


class Commands(unittest.TestCase):
    def test_words(self):
        for n in (16, 64, 256):
            for source in study.sources:
                for form in study.forms:
                    self.assertEqual(study.command(n, 1, source, form, 5)[5:], check.words(n, source, form), "MISMATCH command")
        with patch.dict(study.forms["window"], instead={"fits=never": "fits=window"}):
            with self.assertRaisesRegex(ValueError, "MISMATCH words", msg="MISMATCH put a word in the place of none"):
                study.command(16, 1, "first-half", "window", 5)

    def test_jobs(self):
        own = study.jobs("small", None)
        self.assertEqual((len(own), {j[0] for j in own}, {j[1] for j in own}), (36, {16, 64}, set(check.seeds)), "MISMATCH runs")

        def verdict(*passed, still=()):
            small = {s: {f: dict(yes=(s, f) in passed) for f in study.forms} for s in study.sources}
            return dict(small=small, large={"first-half": {"window": dict(open=list(still))}})
        self.assertEqual({j[2:] for j in study.jobs("large", verdict(("first-half", "window")))}, {("first-half", "window", 33554432)}, "MISMATCH what goes on")
        self.assertEqual(study.jobs("large", verdict()), [], "MISMATCH a form that failed goes on")
        self.assertEqual(study.jobs("long", verdict(still=[20032])), [(256, 20032, "first-half", "window", 67108864)], "MISMATCH what is open")
        self.assertEqual(study.jobs("diagnosis", verdict()), [(256, 20031, "first-half", "waiting", 33554432)], "MISMATCH the diagnosis")
        with self.assertRaisesRegex(ValueError, "MISMATCH a form passed"):
            study.jobs("diagnosis", verdict(("first-half", "chosen")))
        part = dict(small={"first-half": {"waiting": dict(yes=True)}, "found-wide": {}})
        self.assertEqual({j[2:4] for j in study.jobs("large", part)}, {("first-half", "waiting")}, "MISMATCH a form that was not judged")
        part["small"]["first-half"]["waiting"]["yes"] = False
        self.assertEqual(study.jobs("large", part), [], "MISMATCH nothing passed")
        with self.assertRaisesRegex(ValueError, "MISMATCH a form has not been judged"):
            study.jobs("diagnosis", part)


class Program(unittest.TestCase):
    """What e2.exe takes. Needs a build."""
    def test_refusals(self):
        """Each command that is refused is one that runs, with a word more or less. It is refused for
        the reason given."""
        n, seed, steps, change = "16", str(study.seeds[0]), "20000", "change=9000:kept"
        make = [study.centre.exe, "--generate", n, "4", seed, steps], [study.centre.exe, "--generate-change", n, "4", seed, "9000", steps]
        plain, changed = (subprocess.check_output(own) for own in make)
        # Blocks after an admission exclude stale= and change= by themselves.
        base = [w for w in study.centre.command(16, seed, "first-half", "centred", int(steps)) if not w.startswith("after=")]

        def error(words):
            own = [w for w in base if w.split("=")[0] not in {x.split("=")[0] for x in words}]
            out = subprocess.run([*own, *words], input=changed if change in words else plain, capture_output=True, text=False)
            return out.stderr.decode() if out.returncode else None

        kept, waiting = "evidence=chosen", "watch=waiting"
        cases = (([], ["evidence=all"], "setting: evidence"), ([kept], ["watch=always"], "setting: watch"),
                 ([], [waiting], "watching while waiting needs kept evidence"), ([kept, waiting], [], None),
                 ([kept], ["fits=window"], "a step for each window needs"), ([kept, waiting, "fits=window"], [], None),
                 (["copies=both"], [kept], "keeping evidence needs"), (["stale=remove"], [kept], "keeping evidence needs"),
                 ([change], [kept], "evidence is kept only where"), ([kept, "heads=look"], [waiting], "no look comes after an admission"))
        with ThreadPoolExecutor(3) as pool:
            alone, more = (list(pool.map(error, own)) for own in ([a for a, *_ in cases], [a + b for a, b, _ in cases]))
        for (words, added, why), one, two in zip(cases, alone, more):
            with self.subTest(words=words, added=added):
                self.assertIsNone(one, f"MISMATCH {words} is refused")
                if why:
                    self.assertIn(why, two or "", f"MISMATCH {added} beside {words} is not refused for this reason")


if __name__ == "__main__":
    unittest.main()
