"""Hand checks of the rule, the runner, the tables and check.py. The learners run on a short stream
at 16 drawers only. Invented series are made of the development records of runs/e2-centre.
Needs a build. Writes in temporary folders only."""
from concurrent.futures import ThreadPoolExecutor
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
from threading import Event, Lock
import unittest
from unittest.mock import patch

import check
from rule import judge
import study
import tables

rule, x = study.settings["rule"], 16384000


def both(handed, found):
    """The verdict of rule.py, after comparing it with that of check.py."""
    own = judge(rule, handed, found)
    if own != check.judge(found, handed):
        raise AssertionError(f"MISMATCH the two rules: {own}, {check.judge(found, handed)}")
    return own


class Rule(unittest.TestCase):
    def expect(self, verdict, tie, handed, found, says):
        own = both(handed, found)
        self.assertEqual((own["verdict"], own["tie"]), (verdict, tie), f"MISMATCH {says}")
        return own

    def test_twice(self):
        self.expect("holds", True, [x]*10, [2*x]*10, "exactly twice")
        self.expect("fails", False, [x]*10, [2*x + 3]*10, "above twice")
        self.expect("holds", False, [x]*10, [2*x - 3]*10, "below twice")
        # The next check of the finest grid.
        self.expect("fails", False, [x]*10, [round(2*x*2**(1/16))]*10, "one step above twice")

    def test_rounding(self):
        self.expect("holds", True, [21247419]*10, [42494839]*10, "a doubling that rounding makes longer")
        grid = check.starts(16, study.pulls)
        late = [(a, b) for a, b in zip(grid, grid[16:]) if b > 2*a]
        self.assertEqual(len(late), 57, "MISMATCH doublings past twice")
        for a, b in zip(grid, grid[16:]):
            self.expect("holds", True, [a]*10, [b]*10, f"a doubling from {a}")
        for a, b in zip(grid[40:], grid[57:]):
            self.expect("fails", False, [a]*10, [b]*10, f"a doubling and a step from {a}")

    def test_middle_two(self):
        self.expect("holds", True, [1000]*5 + [3000]*5, [4000]*10, "the middle two of an even count")
        self.expect("fails", False, [1000]*5 + [3000]*5, [4000]*5 + [4008]*5, "the middle two above twice")

    def test_counts(self):
        for came, verdict in ((0, "fails"), (4, "fails"), (5, "no verdict"), (6, "holds"), (10, "holds")):
            self.expect(verdict, came > 0, [x]*10, [2*x]*came + [None]*(10 - came), f"{came} arrivals")
        self.expect("no verdict", False, [x]*10, [4*x]*5 + [None]*5, "exactly 5, all late")
        self.expect("fails", False, [x]*10, [4*x]*6 + [None]*4, "6 arrivals, all late")
        for came in (0, 5):
            self.expect("undecided", False, [x]*came + [None]*(10 - came), [x]*10, f"{came} handed arrivals")
        self.expect("holds", False, [x]*6 + [None]*4, [None]*4 + [x]*6, "arrivals on different streams")

    def test_seeds(self):
        for a, b in ((9, 10), (10, 11)):
            for f in (lambda: judge(rule, [x]*a, [x]*b), lambda: check.judge([x]*b, [x]*a)):
                with self.assertRaisesRegex(ValueError, "MISMATCH number of streams", msg="MISMATCH accepted a stream less"):
                    f()

    def test_numbers(self):
        self.assertEqual([rule[k] for k in ("seeds", "most", "factor", "rounding", "decides", "beside")], [10, 5, 2, 2, "finest", "T"], "MISMATCH numbers")
        self.assertEqual(rule["limits"], check.found, "MISMATCH limits")


class Grids(unittest.TestCase):
    def test_relapse(self):
        """Only the finest grid sees the relapse between two of the usual checks."""
        steps, pin = 65536, float(check.pin)
        r = dict(blocks=[[at, 0., 0, 0, 0, 0, [0.]*160, []] for at in check.starts(4, steps)], checks=[[at, 0., 0., 0., 0.] for at in check.starts(16, steps)])
        self.assertEqual(check.reached(r, steps), dict(T=1000, fine=1000, finest=1000), "MISMATCH no miss")
        at = r["checks"][-2]
        self.assertNotIn(at[0], [b[0] for b in r["blocks"]], "MISMATCH the check chosen")
        for error, finest in ((pin*1.01, r["checks"][-1][0]), (pin*.99, 1000)):
            at[1] = error
            self.assertEqual(check.reached(r, steps), dict(T=1000, fine=1000, finest=finest), "MISMATCH a relapse")
        r["checks"][0][1] = 1e-9
        with self.assertRaisesRegex(ValueError, "MISMATCH error", msg="MISMATCH accepted two errors at one check"):
            check.reached(r, steps)
        for damage in (lambda c: c.pop(7), lambda c: c.insert(3, c.pop(4))):
            own = copy.deepcopy(r)
            damage(own["checks"])
            with self.assertRaisesRegex(ValueError, "MISMATCH checks", msg="MISMATCH accepted a damaged grid"):
                check.reached(own, steps)

    def test_one_end(self):
        ends = [check.starts(per, study.pulls)[-1] for per in (1, 4, 16)]
        self.assertEqual(ends, [65536000]*3, "MISMATCH last check")
        self.assertEqual(study.dense_grid(study.pulls), check.starts(16, study.pulls), "MISMATCH two finest grids")


class Commands(unittest.TestCase):
    def test_words(self):
        study.check_commands()
        for drawers in (16, 64, 256):
            for source in study.sources:
                own = study.command(drawers, 1, source, 5)
                self.assertEqual(own[5:], check.words(drawers, source), "MISMATCH command")
                self.assertEqual(own[:-1], study.centre.command(drawers, 1, source, "centred", 5), "MISMATCH one word more")
        with patch.dict(study.settings["commands"], supplied=study.settings["commands"]["oracle"]):
            with self.assertRaisesRegex(ValueError, "MISMATCH command", msg="MISMATCH accepted another command"):
                study.check_commands()

    def test_jobs(self):
        own = study.jobs("series")
        self.assertEqual(len(own), 40, "MISMATCH runs")
        self.assertEqual({j[1] for j in own}, set(check.seeds), "MISMATCH seeds")
        self.assertEqual({(j[0], j[3]) for j in own}, {(256, 67108864)}, "MISMATCH size or length")
        self.assertEqual({j[1] for j in study.jobs("replay")}, {20031, 20032, 20033}, "MISMATCH development seeds")
        self.assertEqual(len(study.jobs("replay")), 36, "MISMATCH replays")


class Runner(unittest.TestCase):
    def test_queue(self):
        """The number of processes follows the file on the way, and a broken job stops no other."""
        lock, now, most, opened, lowered = Lock(), [0], {}, Event(), Event()
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder)/"n"
            file.write_text("3\n")

            def do(job):
                job, = job
                with lock:
                    now[0] += 1
                    most[job] = now[0]
                    if now[0] == 3:
                        opened.set()
                opened.wait(10)
                if job == 2:
                    file.write_text("1")
                    lowered.set()
                lowered.wait(10)
                with lock:
                    now[0] -= 1
                if job == 4:
                    raise RuntimeError("x")
                return job
            with patch("builtins.print"), self.assertRaisesRegex(ValueError, "1 of 9 jobs", msg="MISMATCH a broken job"):
                study.queue([(k,) for k in range(9)], study.limit(2, file), do, pause=.05)
            self.assertEqual(set(most), set(range(9)), "MISMATCH a job left out")
            self.assertEqual(max(most.values()), 3, "MISMATCH processes")
            self.assertTrue(all(most[j] == 1 for j in (7, 8)), "MISMATCH processes after the change")

    def test_limit(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder)/"n"
            own = study.limit(5, file)
            for text, number in ((None, 5), ("8", 8), ("", 8), ("0", 8), ("9", 8), ("4\n", 4), ("-1", 4)):
                if text is not None:
                    file.write_text(text)
                self.assertEqual(own(), number, f"MISMATCH number of processes for {text}")

    def test_acceptable(self):
        good = dict(stream_digest="d", failed=None, head_updates=11050, T=1000, fine=1000, finest=1000, blocks=[[1000, .001]], checks=[[1000, .001], [1044, .002]])
        study.acceptable(good, "d", 11050)
        study.acceptable(good | dict(failed=3, head_updates=3, T=None, fine=None, finest=None), "d", 11050)
        for change in (dict(stream_digest="e"), dict(head_updates=4), dict(failed=3), dict(checks=[]), dict(checks=good["checks"][:1]), dict(finest=1044),
                       dict(checks=[[1000, .0010001], [1044, .002]]), dict(checks=[[1000, .001], [1044, .9]]), dict(checks=good["checks"][::-1])):
            with self.assertRaisesRegex(ValueError, "MISMATCH", msg=f"MISMATCH accepted {change}"):
                study.acceptable(good | change, "d", 11050)

    def test_repeats(self):
        old = dict(blocks=[[0, .1], [50000, .2]], final=[7], failed=None, head_updates=60000, T=0, processor_seconds=1)
        new = dict(old, processor_seconds=2, finest=0, checks=[1])
        self.assertTrue(study.repeats(new, old, 60000, True), "MISMATCH a replay")
        for k, v in dict(blocks=[[0, .1]], final=[8], T=None, head_updates=59999).items():
            self.assertFalse(study.repeats(dict(new, **{k: v}), old, 60000, True), f"MISMATCH another {k}")
        self.assertTrue(study.repeats(dict(new, blocks=[[0, .1]], head_updates=20000), old, 20000, False), "MISMATCH a prefix")
        self.assertFalse(study.repeats(dict(new, blocks=[[0, .3]], head_updates=20000), old, 20000, False), "MISMATCH another prefix")

    def test_resume(self):
        """A stream comes from memory or is made once. A second pass runs nothing and makes no
        stream, a failed learner included. A record of something else is refused."""
        made, ran = [], []

        def output(command, input=None):
            if input is None:
                made.append(command[4])
                return bytes([int(command[4]) % 251]*10)
            ran.append(command)
            failed = 2 if "supplied" in command else None
            return json.dumps(dict(stream_digest=hashlib.md5(input).hexdigest(), failed=failed, head_updates=failed or 4, final=None, blocks=[], checks=[],
                                   processor_seconds=1, **dict.fromkeys(("T", "fine", "finest")))).encode()

        def go(program="p", steps=4):
            jobs = [(256, seed, source, steps) for seed in (20301, 20302) for source in ("supplied", "oracle")]
            streams = {seed: study.Stream("series", 256, seed, steps, program) for seed in (20301, 20302)}
            return study.queue(jobs, lambda: 4, lambda job: study.work("series", job, streams[job[1]], program), pause=.05)
        with tempfile.TemporaryDirectory() as folder, patch.object(study, "root", Path(folder)), patch("builtins.print"), patch.object(
                study.subprocess, "check_output", output), patch.object(study.fresh, "program", lambda: "p"), patch.multiple(
                study.fresh, create=True, commit="c", compiler="5"):
            (Path(folder)/"series").mkdir()
            self.assertEqual(go(), [1]*4, "MISMATCH first pass")
            self.assertEqual(sorted(made), ["20301", "20302"], "MISMATCH streams made")
            self.assertEqual((go(), len(made), len(ran)), ([0]*4, 2, 4), "MISMATCH second pass")
            kept = Path(folder)/"series/20302/oracle.json"
            kept.write_text(kept.read_text()[:-9])
            self.assertEqual((sorted(go()), len(ran)), ([0, 0, 0, 1], 5), "MISMATCH a run cut short")
            with self.assertRaisesRegex(ValueError, "4 of 4 jobs", msg="MISMATCH accepted another program"):
                go("q")


class Invented(unittest.TestCase):
    """Ten invented streams from three recorded ones, in the tables and in check.py."""
    @classmethod
    def setUpClass(cls):
        cls.runs, grid = {}, check.starts(16, study.pulls)
        for i, seed in enumerate(check.seeds):
            for source in study.sources:
                r = copy.deepcopy(study.centre.saved(256, 20031 + i % 3, source, "centred"))
                for b in r["blocks"]:
                    b[1] *= 1 + i/50
                    b[6] = [d*(1 + i/50) for d in b[6]]
                by = {b[0]: b for b in r["blocks"]}
                last = r["checks"] = []
                for at in grid:
                    b = by.get(at)
                    last.append([at, b[1], *check.group(256, b[6]).values()] if b else [at, *last[-1][1:]])
                r.update(check.reached(r, study.pulls))
                cls.runs[seed, source] = r
        r = cls.runs[20304, "found-wide"]
        r.update(failed=70000, T=None, fine=None, finest=None, final=None, blocks=r["blocks"][:9], checks=r["checks"][:33])
        cls.by = {(seed, source): check.figures(source, r) for (seed, source), r in cls.runs.items()}
        cls.built, cls.judged = tables.build(cls.runs), tables.verdicts(cls.runs)

    def agree(self, folder, built):
        """All of check.py that needs no stream."""
        by = self.by
        late = {k: r for k, r in self.runs.items() if k[1] in check.found and by[k]["failed_at"] is None}
        times = {(source, grid): [by[seed, source][grid] for seed in check.seeds] for source in check.sources for grid in check.grids}
        with patch.object(study, "root", Path(folder)), patch("builtins.print"):
            for name, rows in built.items():
                tables.write(name, rows)
        # check.py was loaded by name, so its functions read its own root.
        with patch.object(check, "root", Path(folder)):
            check.matched("seeds", ("seed", "source"), {(str(s), a): r for (s, a), r in by.items()})
            check.matched("table", ("source", "figure"), check.summed(by))
            check.matched("ratios", ("source", "grid"), check.beside(times))
            check.matched("deadline", ("seed", "source"), check.allowed(times, late))
        return check.verdicts(times, [f"{a} on {s}" for (s, a), r in by.items() if r["failed_at"] is not None])

    def test_agree(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(self.agree(folder, self.built), self.judged, "MISMATCH verdicts")
        self.assertEqual(self.judged["failed"], ["found-wide on 20304"], "MISMATCH failed run")
        self.assertEqual(self.judged["decides"]["finding with at most 2N items"]["arrivals"], 9, "MISMATCH a failed run arrives")
        self.assertEqual(len(self.built["deadline"]), 19, "MISMATCH rows at the allowed time")

    def test_every_figure(self):
        """A change in any column of any table is found."""
        for name, rows in self.built.items():
            for k in dict.fromkeys(k for row in rows for k in row):
                row = next(i for i, r in enumerate(rows) if r.get(k) is not None) if any(r.get(k) is not None for r in rows) else None
                if row is None:
                    continue
                built = {name: rows[:row] + [dict(rows[row], **{k: "x" if isinstance(rows[row][k], str) else rows[row][k]*1.001 + 1})] + rows[row+1:]}
                with tempfile.TemporaryDirectory() as folder, self.assertRaises(ValueError, msg=f"MISMATCH {k} of {name} unread"):
                    self.agree(folder, self.built | built)

    def test_damage(self):
        """check.py refuses a run whose saved arrival, length or items do not fit its blocks and events."""
        r = self.runs[20301, "first-half"]
        for says, change in dict(arrival=dict(T=1000), length=dict(final=[5, *r["final"][1:]]), checks=dict(checks=r["checks"][:-1]),
                                 items=dict(items=r["items"][1:])).items():
            with self.assertRaisesRegex(ValueError, "MISMATCH .*" + says, msg=f"MISMATCH accepted another {says}"):
                check.figures("first-half", r | change)
        with self.assertRaisesRegex(ValueError, "failed run", msg="MISMATCH accepted a failed run that arrives"):
            check.figures("first-half", r | dict(failed=5))

    def test_coins(self):
        """Items on both handles of a coin are no copies, and none of them goes for the other."""
        r = copy.deepcopy(self.runs[20301, "first-half"])
        host, born, rows = 510, 60000000, []
        for h in (host, host + 1):
            r["items"].append(dict(r["items"][0], host=h, born=born, true=[]))
            r["growth"]["events"].append([born, h, 0, .2, None])
            r["final"][7].append([h, born, 1, .25])
        for gone in ([], [[born + 5, host, born, host + 1]]):
            own = dict(r, removals=r["removals"] + gone)
            rows.append(tables.seed_row(20301, "first-half", own))
            self.assertEqual([rows[-1][k] for k in ("copies", "coin_items", "wrongly_removed")], [0, 2, len(gone)], "MISMATCH items of a coin")
            self.assertEqual(check.items(own)["copies"], 0, "MISMATCH copies of a coin")
            self.assertEqual(check.counted(256, own, study.pulls)["wrongly_removed"], len(gone), "MISMATCH removal on a coin")

    def test_checksum(self):
        path = Path("runs/e2-centre/256-20031/oracle-centred.json")
        own = json.loads(path.read_text())
        check.record(path, own["command"], own["sha256"])
        own["result"]["blocks"][3][1] *= 1.0001
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"x.json"
            path.write_text(json.dumps(own))
            with self.assertRaisesRegex(ValueError, "MISMATCH checksum", msg="MISMATCH accepted another figure"):
                check.record(path, own["command"], own["sha256"])

    def test_grids_differ(self):
        with patch.dict(self.runs, {(s, "supplied"): dict(self.runs[s, "supplied"], T=x, finest=x*3//4) for s in check.seeds}):
            with patch.dict(self.runs, {(s, "first-half"): dict(self.runs[s, "first-half"], T=2*x, finest=2*x) for s in check.seeds}):
                own = tables.verdicts(self.runs)
        says = check.found["first-half"]
        self.assertEqual([own[k][says]["verdict"] for k in ("decides", "beside")], ["fails", "holds"], "MISMATCH the grid that decides")
        self.assertFalse(own["grids_agree"][says], "MISMATCH two grids that differ")


class Collect(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        for seed in study.seeds("series"):
            (self.root/"series"/str(seed)).mkdir(parents=True)
            self.put(seed, "stream", dict(md5="d"))
            for source in study.sources:
                self.put(seed, source, self.result())

    def result(self, **change):
        return dict(stream_digest="d", failed=None, head_updates=study.pulls, T=1000, fine=1000, finest=1000, blocks=[[1000, .001]],
                    checks=[[at, .001] for at in study.dense_grid(study.pulls)]) | change

    def put(self, seed, name, result, program="p", other=None):
        own = study.generator(256, seed, study.pulls) if name == "stream" else study.command(256, seed, other or name, study.pulls)
        study.fresh.save(self.root/"series"/str(seed)/f"{name}.json", dict(
            commit="c", program=program, command=own, inputs=study.fresh.digest([program, own, "s"]), sha256="s", checksum=study.fresh.checksum(result), result=result))

    def collect(self):
        with patch.object(study, "root", self.root):
            return tables.collect()

    def test_whole(self):
        self.put(20305, "supplied", self.result(failed=9, head_updates=9, T=None, fine=None, finest=None))
        runs, commits = self.collect()
        self.assertEqual((len(runs), commits), (40, {"c"}), "MISMATCH runs")

    def test_refused(self):
        own = self.root/"series/20305/supplied.json"
        text = own.read_text()
        for damage in (lambda: own.unlink(), lambda: own.write_text(text[:-9]), lambda: own.write_text(text.replace('"fine": 1000', '"fine": 2000')),
                       lambda: self.put(20305, "supplied", self.result(), other="oracle"), lambda: self.put(20305, "supplied", self.result(), program="q"),
                       lambda: self.put(20305, "supplied", self.result(stream_digest="e")), lambda: self.put(20305, "supplied", self.result(failed=9)),
                       lambda: (self.root/"series/20305/more.json").write_text("{}")):
            damage()
            with self.assertRaisesRegex(ValueError, "MISMATCH", msg="MISMATCH accepted a damaged series"):
                self.collect()
            self.put(20305, "supplied", self.result())
            self.collect() if not (self.root/"series/20305/more.json").exists() else None

    def test_frozen(self):
        now = {name: (study.root/name).read_bytes() for name in study.own_files}
        for name in study.own_files:
            with patch.object(tables, "then", lambda commit, file: now[file] + (b" " if file == name else b"")):
                if name in check.frozen:
                    with self.assertRaisesRegex(ValueError, "MISMATCH " + name, msg=f"MISMATCH accepted another {name}"):
                        tables.frozen({"c"})
                else:
                    self.assertEqual(tables.frozen({"c"}), [name], "MISMATCH a file that changed since")


class Paired(unittest.TestCase):
    def test_other_story(self):
        """The medians may say less than twice where most streams take more, and the medians decide."""
        handed, found = [4]*4 + [10]*6, [9]*4 + [19]*2 + [21]*4
        runs = {(s, a): dict(T=t, fine=t, finest=t) for a, own in (("supplied", handed), ("first-half", found), ("found-wide", found)) for s, t in zip(check.seeds, own)}
        with patch.dict(rule, rounding=0):
            row = next(tables.ratios(runs))
        self.assertEqual((row["ratio_of_medians"], row["within_twice"], row["joint"]), (1.9, 2, 10), "MISMATCH paired ratios")


class Learners(unittest.TestCase):
    def test_grid_changes_nothing(self):
        steps = 65536
        data = subprocess.check_output(study.generator(16, 20031, steps))
        commands = [study.command(16, 20031, source, steps) for source in study.sources]
        with ThreadPoolExecutor(max_workers=3) as pool:
            outputs = [*pool.map(lambda own: study.fresh.learn(own, data), [own[:k] for own in commands for k in (None, -1)])]
        for source, new, old in zip(study.sources, outputs[::2], outputs[1::2], strict=True):
            if source in check.found:
                self.assertGreater(len(old["growth"]["events"]), 1, "MISMATCH too short a stream to make items")
            self.assertEqual(set(new) - set(old), set(study.new_fields), "MISMATCH fields")
            self.assertEqual(new["ocaml"], old["ocaml"], "MISMATCH compiler")
            self.assertTrue(study.repeats(new, old, steps, True), f"MISMATCH the grid changed {source}")
            study.nested(new, 16, steps)
            self.assertTrue(study.repeats(new, study.centre.saved(16, 20031, source, "centred"), steps, False), f"MISMATCH {source} left its record")
            self.assertEqual([c[0] for c in new["checks"]], check.starts(16, steps), "MISMATCH checks")

    def test_refused(self):
        own = study.command(16, 20031, "oracle", 20000)
        for words in ([*own[:-1], "grid=8"], [*own, "grid=16"], [*own, "change=5000:kept"]):
            done = subprocess.run(words, input=b"", capture_output=True)
            self.assertIn(b"setting", done.stderr, f"MISMATCH accepted {words[-1]}")


if __name__ == "__main__":
    unittest.main()
