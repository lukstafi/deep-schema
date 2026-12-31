"""Exact fixtures only. Learners run on one short stream to compare one command with another,
never to judge an error. Every file goes to a folder that is removed again."""
import contextlib
import copy
import csv
import hashlib
import io
import itertools
import json
from pathlib import Path
import subprocess
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import check
import study as s
import tables as t

STEPS = 80000


def refuses(test, says, f, *args):
    with test.assertRaisesRegex(ValueError, "MISMATCH " + says, msg=f"MISMATCH accepted {says}"):
        f(*args)


def verdicts(**times):
    """Both judgements of thirty made-up streams, whose times by arm are given as (count, T) pairs."""
    arms = {arm: [T for count, T in times.get(arm.replace("-", "_"), []) for _ in range(count)] for arm in s.arms}
    arms = {arm: own + [None]*(30-len(own)) for arm, own in arms.items()}
    rows = [dict(drawers=n, seed=i, arm=arm, failed_at=5 if T is None and i == 29 else None, T=T, fine=T, D=.1, below=0)
            for n in s.sizes for arm, own in arms.items() for i, T in enumerate(own)]
    table = [t.summarise([r for r in rows if (r["drawers"], r["arm"]) == (n, arm)]) for n in s.sizes for arm in s.arms]
    out, again = json.loads(json.dumps(t.verdict(table))), check.judge(arms)
    for n in s.sizes:
        if out[str(n)] != again:
            raise AssertionError(f"MISMATCH two verdicts on {times}: {out[str(n)]} {again}")
    return [again[k] for k in ("keeping", *s.settings["rule"]["limits"].values())]


class Rule(unittest.TestCase):
    def expect(self, keeping, half, wide, **times):
        self.assertEqual(verdicts(**times), [keeping, half, wide], f"MISMATCH rule on {times}")

    def test_keeping(self):
        most, few = [(16, 256)], [(14, 256)]
        und = ("undecided", "undecided")
        # The first series at 16 and at 64 drawers.
        self.expect("fails", *und, trace=[(30, 256)], gru=[(23, 1024)])
        self.expect("no verdict", *und, oracle=[(30, 512)])
        self.expect("fails", *und, supplied=few, gru=most, found_wide=[(30, 1)])
        self.expect("no verdict", *und, supplied=few, trace=few, gru=few)
        fine = dict(supplied=[(30, 128)], found_half=[(30, 128)], found_wide=[(30, 128)])
        self.expect("holds", "holds", "holds", **fine)
        self.expect("fails", "holds", "holds", **fine, trace=[(30, 256)])
        self.expect("holds", "holds", "holds", **fine, trace=[(30, 257)])
        self.expect("holds", "holds", "holds", **fine, trace=[(15, 1)], gru=[(15, 1)])
        self.expect("fails", "holds", "holds", **fine, trace=[(30, 512)], gru=most)

    def test_finding(self):
        supply = dict(supplied=[(16, 128)])
        for own, says in (([(30, 256)], "holds"), ([(30, 257)], "fails"), ([(16, 1)], "holds"), ([(15, 1)], "no verdict"),
                          ([(15, 257)], "fails"), ([(14, 1)], "fails"), ([], "fails"),
                          # An even count averages the two middle times.
                          ([(15, 256), (15, 512)], "fails"), ([(15, 128), (15, 256)], "holds"), ([(16, 256), (14, 512)], "holds")):
            for other, word in (([(30, 1)], "holds"), ([], "fails")):
                self.expect("holds", says, word, **supply, found_half=own, found_wide=other)
                self.expect("holds", word, says, **supply, found_half=other, found_wide=own)

    def test_split(self):
        # Fifteen of thirty is neither most arriving nor most missing.
        und = ("undecided", "undecided")
        self.expect("no verdict", *und, supplied=[(15, 128)], trace=[(30, 1)], found_wide=[(30, 1)])
        self.expect("no verdict", *und, supplied=[(14, 128)], trace=[(15, 1)])

    def test_grid_of_cases(self):
        """Both judgements agree on every mix of counts and times near a limit."""
        own = [[], [(14, 1)], [(15, 1)], [(16, 1)], [(16, 256)], [(16, 257)], [(15, 256), (1, 300)]]
        for supplied, trace, half in itertools.product(own, own, own):
            verdicts(supplied=[(c, v//2 or 1) for c, v in supplied], trace=trace, found_half=half)

    def test_seeds(self):
        rows = [dict(drawers=n, arm=arm, seeds=30-(arm == "gru"), T_arrivals=0, T_median=None) for n in s.sizes for arm in s.arms]
        refuses(self, "number of seeds", t.verdict, rows)
        refuses(self, "number of seeds", check.judge, {arm: [None]*(30-(arm == "gru")) for arm in s.arms})

    def test_numbers(self):
        rule = s.settings["rule"]
        self.assertEqual((rule["seeds"], rule["most"], rule["factor"]), (30, 15, 2), "MISMATCH numbers of the rule")
        self.assertEqual(rule["limits"], {"found-half": "finding with at most N/2 items", "found-wide": "finding with at most 2N items"},
                         "MISMATCH names of the limits")


class Tables(unittest.TestCase):
    def test_arrival(self):
        pin = t.pins[16]
        ends = [1000, 1189, 2000, 4000, 8000]

        def run(*errors):
            blocks = [[at, float(e), 0, 0, 0, 0, [], []] for at, e in zip(ends, errors)]
            return check.arrives(check.doubling(blocks), pin), check.arrives(blocks, pin)
        self.assertEqual(run(0, 0, 0, 1, 0), (8000, 8000), "MISMATCH relapse")
        self.assertEqual(run(0, 1, 0, 0, 0), (1000, 2000), "MISMATCH grids")
        self.assertEqual(run(0, 0, 0, 0, pin), (None, None), "MISMATCH strict")

    def test_ratios(self):
        # Medians of each arm's own arrivals may tell another story than the pairs.
        times = dict(supplied=[1, 2, 8, None], trace=[2, 8, 8, 4], gru=[None]*4)
        rows = [dict(seed=i, arm=arm, T=v, fine=v) for arm, own in times.items() for i, v in enumerate(own)]
        for row in t.ratio_rows(16, rows):
            a, b = ([dict(T=v, fine=v) for v in times.get(row[k], [None]*4)] for k in ("arm", "against"))
            again = check.beside(a, b, row["grid"])
            self.assertEqual({k: row[k] for k in again}, again, "MISMATCH two ratios")
            if (row["arm"], row["against"]) == ("trace", "supplied"):
                self.assertEqual([row[k] for k in ("ratio_of_medians", "joint", "median", "within_twice")], [3, 3, 2, 2], "MISMATCH ratio")
            if row["arm"] == "gru":
                self.assertIsNone(row["ratio_of_medians"], "MISMATCH empty ratio")

    def test_failed(self):
        rows = [dict(drawers=16, seed=i, arm="gru", failed_at=f, T=T, fine=T, D=.1, below=0) for i, (f, T) in enumerate([(None, 4), (9, None), (None, 2)])]
        out = t.summarise(rows)
        self.assertEqual((out["seeds"], out["failed"], out["T_arrivals"], out["T_median"]), (3, 1, 2, 3), "MISMATCH failed run")
        self.assertNotIn("D", out, "MISMATCH mean of survivors")
        check.compare({k: "" if v is None else str(v) for k, v in out.items()},
                      check.total([dict(failed_at=r["failed_at"], T=r["T"], fine=r["fine"]) for r in rows]), "gru")
        self.assertEqual(check.read(16, "gru", dict(failed=3, T=None, fine=None), 1, b"")["failed_at"], 3, "MISMATCH failed read")

    def test_compare(self):
        check.compare(dict(T="", D="0.1"), dict(T=None, D=.1), "x")
        for own in (dict(T=1), dict(D=.2), dict(D=None)):
            refuses(self, "", check.compare, dict(T="", D="0.1"), own, "x")

    def test_take(self):
        table = {("16", "gru", "1", "2"): dict(D="0.1"), ("16", "gru", "1", "3"): dict(D="0.1")}
        check.take(table, ("16", "gru", "1"), {2: dict(D=.1)})
        self.assertEqual(list(table), [("16", "gru", "1", "3")], "MISMATCH left over")
        refuses(self, "no row", check.take, table, ("16", "gru", "1"), {4: dict(D=.1)})

    def test_prefix(self):
        data, words = bytes(range(256))*2100, ["gru"]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "gru.json"
            for seen, command, good in ((data[:524289], "524288", True), (data[1:524290], "524288", False), (data[:524289], "524289", False)):
                path.write_text(json.dumps(dict(command=[check.generator, "64", "4", "20031", command, *words], sha256=hashlib.sha256(seen).hexdigest(),
                                                result=dict(stream_digest=hashlib.md5(seen).hexdigest()))))
                if good:
                    check.prefix_run(path, words, data)
                else:
                    refuses(self, "shortened run", check.prefix_run, path, words, data)


class Commands(unittest.TestCase):
    def test_seeds(self):
        self.assertEqual(s.seeds("series"), list(range(20201, 20231)), "MISMATCH series")
        for change in (dict(series=[20201, 20231]), dict(series=[20200, 20229]), dict(trial=[20031, 20032, 20201])):
            with patch.dict(s.settings, change):
                refuses(self, "seeds", s.seeds, "series")

    def test_jobs(self):
        own = s.jobs("series")
        self.assertEqual((len(own), len(set(own))), (360, 360), "MISMATCH number of runs")
        self.assertTrue(all(steps == 65536*n for n, _, _, steps in own), "MISMATCH length")
        self.assertEqual([job[:3] for job in own[:2]], [(64, 20201, "gru"), (64, 20202, "gru")], "MISMATCH order")
        short = [job for job in s.jobs("trial") if job[3] != 65536*job[0]]
        self.assertEqual(sorted(short), [(64, 20031, "gru", 524288), (64, 20031, "trace", 524288)], "MISMATCH trial")

    def test_commands(self):
        s.check_commands()
        for n in s.sizes:
            half, wide, supplied = (s.command(n, 1, arm) for arm in ("found-half", "found-wide", "supplied"))
            self.assertEqual([(a, b) for a, b in zip(half, wide, strict=True) if a != b], [(str(n//2), str(2*n))], "MISMATCH limits")
            self.assertEqual([w for w in half[10:] if w != "fits=restart"], supplied[10:], "MISMATCH item settings")
            for arm in s.arms:
                self.assertEqual(check.words(n, arm, s.settings["commands"][str(n)]), s.command(n, 1, arm)[5:], "MISMATCH words")
        for arm in s.arms:
            changed = copy.deepcopy(s.settings["commands"])
            changed["64"][arm] = changed["64"][arm].replace(" pair ", " visits ")
            with patch.dict(s.settings, commands=changed):
                refuses(self, "command", s.check_commands)
        own = s.settings["commands"]["16"]
        refuses(self, "command", check.words, 16, "found-half", {**own, "found-half": own["found-wide"]})
        refuses(self, "the found arms", check.words, 16, "found-half", {**own, "found-half": own["found-half"] + " look=7"})


def invented(command, data):
    """A learner's output, from nothing but its input. Some take longer than others."""
    time.sleep(.001*(len(command[5]) % 7))
    seen = hashlib.md5(json.dumps(command).encode() + data).hexdigest()
    return dict(stream_digest=hashlib.md5(data).hexdigest(), processor_seconds=1, failed=None, seen=seen)


class Plain(unittest.TestCase):
    def test_two_levels(self):
        """A replay takes other times, on another machine, before a change and after it."""
        def run(seconds, host, at_change=.5, before=True):
            own = dict(processor_seconds=seconds, steps_per_second=1/seconds, peak_heap_bytes=8, ocaml="5", host_id=host)
            return dict(own, T=2000, before=dict(own, T=1000, D=at_change, before=None) if before else None)
        self.assertEqual(s.plain(run(1, "a")), s.plain(run(2, "b")), "MISMATCH a replay across a change")
        self.assertEqual(s.plain(run(1, "a", before=False)), s.plain(run(2, "b", before=False)), "MISMATCH a replay of a new learner")
        self.assertNotEqual(s.plain(run(1, "a")), s.plain(run(1, "a", .6)), "MISMATCH another learner before the change")
        self.assertNotEqual(s.plain(run(1, "a")), s.plain(run(1, "a", before=False)), "MISMATCH a learner that began at the change")


class Runner(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.jobs = [(16, seed, arm, 65536*16) for seed in (20201, 20202) for arm in s.arms]

    def work(self, name="a", workers=1, learner=invented, phase="series", commit="1", program="p"):
        root = s.directory(self.root / name)
        s.directory(root / phase)
        with (patch.multiple(s, root=root, learn=learner, program=lambda: program, commit=commit, compiler="x", create=True),
              contextlib.redirect_stdout(io.StringIO())):
            data = {}
            for n, seed in sorted({job[:2] for job in self.jobs}):
                data[n, seed] = s.stream(phase, n, seed, program)
            spent = s.queue(self.jobs, workers, lambda job: s.run(phase, job, data[job[:2]], program))
        return {p.relative_to(root): p.read_text() for p in root.rglob("*.json")}, spent

    def test_workers(self):
        one, three = self.work("one")[0], self.work("three", workers=3)[0]
        self.assertEqual(len(one), 14, "MISMATCH number of records")
        self.assertEqual(one, three, "MISMATCH workers change a record")

    def test_resume(self):
        first, spent = self.work()
        self.assertEqual(spent, [1]*12, "MISMATCH first run")
        again, spent = self.work(commit="2", workers=2, learner=None)
        self.assertEqual((again, spent), (first, [0]*12), "MISMATCH a new commit repeats runs")
        cut = self.root / "a/series/16-20201/gru.json"
        cut.write_text(cut.read_text()[:-40])
        again, spent = self.work()
        self.assertEqual((again, sum(spent)), (first, 1), "MISMATCH interrupted run")

    def test_refuses(self):
        self.work()
        refuses(self, ".* whole record", self.work, "a", 1, invented, "series", "1", "q")
        path = self.root / "a/series/16-20201/gru.json"
        whole = path.read_text()
        for change in (("\"seen\": \"", "\"seen\": \"0"), ("\"trace\"", "\"gru\""), ("\"16\"", "\"17\"")):
            path.write_text(whole.replace(*change))
            if path.read_text() != whole:
                refuses(self, "1 of 12 jobs broke", self.work)
                self.assertEqual(path.read_text(), whole.replace(*change), "MISMATCH overwritten")
        path.unlink()
        path.symlink_to(self.root / "a/series/16-20201/trace.json")
        refuses(self, "1 of 12 jobs broke", self.work)
        # The trial has nothing to lose, so there another program's records are replaced.
        with patch.object(s, "repeats", lambda *_: None):
            self.work("b", phase="trial")
            self.assertEqual(self.work("b", phase="trial", program="q")[1], [1]*12, "MISMATCH trial again")

    def test_one_broken(self):
        def breaks(command, data):
            if command[5] == "trace":
                raise OSError("gone")
            return invented(command, data)
        refuses(self, "2 of 12 jobs broke", self.work, "a", 2, breaks)
        self.assertEqual(self.work()[1].count(1), 2, "MISMATCH others stopped")

    def test_unsaved(self):
        """A result that is refused leaves no record for the next run to keep."""
        def other(command, data):
            return dict(invented(command, data), stream_digest="0")
        refuses(self, "12 of 12 jobs broke", self.work, "a", 1, other)
        self.assertEqual(self.work()[1], [1]*12, "MISMATCH saved a refused result")

        def differs(job, result):
            raise ValueError("MISMATCH record")
        with patch.object(s, "repeats", differs):
            refuses(self, "12 of 12 jobs broke", self.work, "b", 1, invented, "trial")
        with patch.object(s, "repeats", lambda *_: None):
            self.assertEqual(self.work("b", phase="trial")[1], [1]*12, "MISMATCH saved a refused trial")

    def test_changed_program(self):
        seen = iter("p"*4 + "q"*99)
        with patch.object(s, "program", lambda: next(seen)):
            with contextlib.redirect_stdout(io.StringIO()), patch.multiple(s, root=self.root, learn=invented, commit="1", compiler="x", create=True):
                s.directory(self.root / "series")
                data = s.stream("series", 16, 20201, "p")
                refuses(self, "3 of 6", s.queue, self.jobs[:6], 1, lambda job: s.run("series", job, data, "p"))

    def test_queue(self):
        """No process waits for the runs of one seed before it starts the next seed."""
        done, late = threading.Event(), []

        def work(job):
            if job == "gru 1":
                late.append(done.wait(20))
            elif job == "oracle 2":
                done.set()
            return job
        order = ["gru 1", "trace 1", "gru 2", "oracle 2"]
        self.assertEqual((s.queue(order, 2, work), late), (order, [True]), "MISMATCH idle process")


class Collect(unittest.TestCase):
    """What the tables ask of the records, on invented runs."""
    def setUp(self):
        Runner.setUp(self)
        self.jobs = [(16, seed, arm, 65536*16) for seed in (20201, 20202) for arm in s.arms]
        Runner.work(self)
        self.folder = self.root / "a/series/16-20202"
        for name, value in (("root", self.root / "a"), ("jobs", lambda phase: self.jobs)):
            patched = patch.object(s, name, value)
            patched.start()
            self.addCleanup(patched.stop)

    def test_whole(self):
        runs, commits = t.collect("series")
        self.assertEqual((set(runs), commits), ({job[:3] for job in self.jobs}, {"1"}), "MISMATCH collected")

    def test_frozen(self):
        """No rule may be written after its runs, in the tables or in the check."""
        folder, commits = self.root / "repository", []
        (folder / "own").mkdir(parents=True)
        with contextlib.chdir(folder):
            def git(*args):
                return subprocess.check_output(["git", "-c", "user.name=x", "-c", "user.email=x", *args], text=True).strip()
            git("init", "-q")
            for text in ("one", "two"):
                Path("own/settings.json").write_text(text)
                git("add", ".")
                git("commit", "-qm", text)
                commits.append(git("rev-parse", "HEAD"))
            for f, module in ((t.frozen, s), (check.frozen, check)):
                with patch.object(module, "root", Path("own")):
                    f(commits[1:])
                    refuses(self, "settings at", f, commits)
                    refuses(self, "settings at", f, ["0"*40])

    def test_missing(self):
        (self.folder / "gru.json").unlink()
        refuses(self, "runs of 16-20202", t.collect, "series")

    def test_extra(self):
        (self.folder / "gru-2.json").write_text("{}")
        refuses(self, "runs of 16-20202", t.collect, "series")

    def test_seed_missing(self):
        self.jobs.append((16, 20203, "gru", 65536*16))
        refuses(self, "streams", t.collect, "series")

    def test_changed(self):
        path = self.folder / "found-half.json"
        record = json.loads(path.read_text())
        wide = json.loads((self.folder / "found-wide.json").read_text())
        for change in (wide, dict(record, program="q"), dict(record, result=dict(record["result"], T=1)), dict(record, sha256="0")):
            path.write_text(json.dumps(change))
            refuses(self, "record 16-20202 found-half", t.collect, "series")
        other = dict(record, program="q", inputs=s.digest(["q", record["command"], record["sha256"]]))
        path.write_text(json.dumps(other))
        refuses(self, "programs", t.collect, "series")
        # A run on another stream than its seed's, whole in itself.
        other = dict(record, sha256="0", inputs=s.digest(["p", record["command"], "0"]))
        path.write_text(json.dumps(other))
        refuses(self, "record 16-20202 found-half", t.collect, "series")


class Learners(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = subprocess.check_output([str(s.exe), "--generate", "16", "4", "20031", str(STEPS)])

    def learn(self, arm, cap=None):
        command = s.command(16, 20031, arm, STEPS)
        command = [w.replace("look=1024", "look=40") for w in command]
        return s.learn(command[:7] + [str(cap or command[7])] + command[8:], self.data)

    def test_limits(self):
        # One slot more than there are items never binds, and then the runs are the same.
        half, wide = self.learn("found-half"), self.learn("found-wide")
        count = len(wide["growth"]["events"])
        self.assertGreater(count, 8, "MISMATCH fixture never reaches the limit")
        self.assertEqual(check.cut_short(half, wide, 8), wide["growth"]["events"][8][0], "MISMATCH cut")
        self.assertIsNone(check.cut_short(self.learn("found-half", count+1), wide, count+1), "MISMATCH free limit")
        for change, says in ((dict(items=half["items"][:-1]), "items"), (dict(final=[*half["final"][:7], []]), "errors"),
                             (dict(blocks=[[1000, 0]]), "blocks")):
            refuses(self, says, check.cut_short, {**half, **change}, wide, 8)
        refuses(self, "items", check.cut_short, wide, half, 8)
        for r, cap in ((half, 8), (wide, 32)):
            counts, asked = check.grown(16, r, cap)
            self.assertEqual(asked["asked"], asked["refused"] + counts["items"], "MISMATCH requests")
        self.assertGreater(check.grown(16, half, 8)[1]["refused"], 0, "MISMATCH no refusal")
        refuses(self, "limit", check.grown, 16, wide, 8)
        refuses(self, "limit", check.grown, 16, half, 9)

    def test_rows(self):
        """Counts from the study's own rows and from the check's, on what learners printed."""
        wide = self.learn("found-wide")
        # The same run with other pulls chosen and its last two items on the two handles of a
        # coin, which are no copies.
        moved = {v["host"]: coin for v, coin in zip(wide["items"][-2:], (24, 25), strict=True)}
        coins = copy.deepcopy(wide)
        for v in coins["items"]:
            if v["host"] in moved:
                v.update(host=moved[v["host"]], true=[])
            # So few labels choose no pull. Give each item one of its own and two of the last coin.
            if "selected" in v:
                v["selected"] = [*v["true"][:1], 30, 31]
        for own, at in ((coins["growth"]["events"], 1), (coins["final"][7], 0)):
            for v in own:
                v[at] = moved.get(v[at], v[at])
        for arm, cap, r in (("supplied", 8, self.learn("supplied")), ("found-half", 8, self.learn("found-half")),
                            ("found-wide", 32, wide), ("found-wide", 32, coins)):
            items = t.found.item_rows(16, 1, arm, r)
            causes = t.found.cause_rows(16, 1, arm, r, items)
            row = t.seed_row(16, 1, arm, r, items, causes)
            counts, asked = check.grown(16, r, cap)
            self.assertEqual(counts["coin_items"], 2 if r is coins else 0, "MISMATCH coins")
            own = {**counts, **(asked if arm != "supplied" else {})}
            self.assertEqual({k: row[k] for k in own}, own, f"MISMATCH counts of {arm}")
            for table, key, mine in zip((items, causes), ("host", "part"), check.listed(16, r), strict=True):
                by = {v[key]: v for v in table}
                self.assertEqual(set(by), set(mine), f"MISMATCH rows of {arm}")
                for k, v in mine.items():
                    self.assertEqual({f: by[k][f] for f in v}, v, f"MISMATCH row of {arm}")

    def test_weights(self):
        """Counts of weights, updates, fits and checks that differ from what the items give."""
        for arm in s.arms:
            r = self.learn(arm)
            for k in check.weighed(16, arm, r, self.data):
                refuses(self, k, check.weighed, 16, arm, {**r, k: r[k] + 1}, self.data)
        half = self.learn("found-half")
        g = half["growth"]
        for k, v, says in (("full_checks", g["full_checks"] + 1, "full checks"), ("first_full", 1000, "full checks"),
                           ("refusing_checks", max(g["refusals_by_host"]) - 1, "refusing checks"),
                           ("refusing_checks", g["full_checks"] + 2, "refusing checks")):
            refuses(self, says, check.grown, 16, {**half, "growth": {**g, k: v}}, 8)

    def test_columns(self):
        """A change in any column of any table is refused."""
        runs = {arm: self.learn(arm) for arm in s.arms}
        reads = {arm: check.read(16, arm, r, t.pins[16], self.data) for arm, r in runs.items()}
        listed = {arm: check.listed(16, r) for arm, r in runs.items() if arm in check.limits}
        own = dict(seeds=lambda row: reads[row["arm"]], table=lambda row: check.total([reads[row["arm"]]]),
                   items=lambda row: listed[row["arm"]][0][int(row["host"])], causes=lambda row: listed[row["arm"]][1][int(row["part"])],
                   ratios=lambda row: check.beside([reads[row["arm"]]], [reads[row["against"]]], row["grid"]))
        for name, made in t.build({(16, 20031, arm): r for arm, r in runs.items()}).items():
            f = io.StringIO()
            writer = csv.DictWriter(f, dict.fromkeys(k for row in made for k in row))
            writer.writeheader()
            writer.writerows(made)
            f.seek(0)
            for row in csv.DictReader(f):
                mine = own[name](row)
                check.compare(row, mine, name)
                for k in row:
                    if k in mine or k not in check.names:
                        refuses(self, "", check.compare, {**row, k: "9e9"}, mine, f"{k} in {name}")

    def test_states(self):
        """Each reason in the order in which it is looked for."""
        def item(looked=1, missed=0, extra=0, error=.001):
            return dict(looked=looked, missed=missed, extra=extra, error=error)
        for state, own, head in (("missing", [], 0), ("watching", [item(None, None, None)], 0), ("wrong", [item(extra=1)], 0),
                                 ("wrong", [item(missed=1, error=.001), item(error=.002)], 0), ("inaccurate", [item(error=.005)], 0),
                                 ("unread", [item()], .01), ("read", [item(missed=1, error=.002), item()], .009)):
            self.assertEqual([check.standing(own, head), s.found.state(own, head, False)], [state]*2, "MISMATCH state")
        for n in s.sizes:
            for line in ((1/n, 1 - 1/n), (0, 1), (1/n, .98 - 1/n), (.5, .5), (1/n, 1 - 1.2/n), (1/n, 1 - 1.3/n)):
                self.assertEqual(check.climbs(n, line), s.found.climb.miss(n, line, True) <= .1, "MISMATCH climb")

    def test_kinds(self):
        for n in s.sizes:
            self.assertEqual(check.kinds(n), [k for k, _ in s.found.layout["layout"](n, 4)], "MISMATCH kinds")
            owner = s.found.owners(n)
            self.assertEqual([check.cause(n, a) for a in range(3*n//2)], [owner[a] for a in range(3*n//2)], "MISMATCH causes")


if __name__ == "__main__":
    unittest.main()
