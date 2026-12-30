"""Exact fixtures only. Learners run on one short stream to compare one command with another,
never to judge an error. No output files."""
import copy
import csv
import json
from pathlib import Path
import subprocess
import unittest

import check
import study as s

STEPS = 80000
BOTH = ["update=squares:0:value", "group=evidence:0.001:A/8", "look=40", "heads=restart", "after=10"]


def learn(source, *words, cap=32):
    if not hasattr(learn, "data"):
        learn.data = subprocess.check_output([s.e2["exe"], "--generate", "16", "4", "20031", str(STEPS)])
    mode = "parallel" if source.startswith("residual") else "fixed"
    command = [s.e2["exe"], "16", "4", "20031", str(STEPS), source, mode, str(cap), "visits", "pair", "0.1",
               s.e2["pins"]()[16], *words]
    return subprocess.run(command, input=learn.data, capture_output=True)


def result(*args):
    out = learn(*args)
    if out.returncode:
        raise ValueError(out.stderr.decode())
    return json.loads(out.stdout)


class Driver(unittest.TestCase):
    def test_refusals(self):
        for words in (["fits=keep"], ["fits="], ["fits=restart", "fits=restart"]):
            self.assertIn(b"Invalid_argument", learn("residual-age", *words).stderr, f"MISMATCH accepted {words}")
        for source in ("supplied", "local", "random"):
            self.assertIn(b"only the residual test", learn(source, "fits=restart").stderr, f"MISMATCH accepted {source}")

    def test_clocks(self):
        keep, restart = (result("residual-age", *BOTH, *w) for w in ([], ["fits=restart"]))
        steps = s.admissions(keep)
        self.assertGreater(len(steps), 1, "MISMATCH fixture with one admission")
        # The step of the second admission is set by the window. Its shares show the clock.
        self.assertNotEqual(steps, s.admissions(restart), "MISMATCH setting without effect")
        s.split(keep, restart)
        for r in (keep, restart):
            self.assertEqual(len(s.match_rows(learn.data, r)), len(r["growth"]["events"]), "MISMATCH match rows")
            self.assertEqual(check.matches(learn.data, r), r["test_fits"], "MISMATCH check matches")
        self.assertEqual(check.agree(keep, restart), s.split(keep, restart), "MISMATCH check split")


def run(events=((5000, 3, 0, .5), (30000, 9, 1, .4)), **more):
    ends = [[at, .1, 0, 0, 0, 0, [], []] for at in (1000, 20000, 40000)]
    return dict(dict(failed=None, growth=dict(events=[[*e, None] for e in events]), items=[1], selection=.2, blocks=ends,
                     after=[[5000, .1, 0, 0, .2]], final=[60000, .1]), **more)


def row(n, seed, arm, **change):
    return dict(dict(drawers=n, seed=seed, arm=arm, failed_at=None, D=.002, below=1, arrival=4000, fine=4000, copies=20,
                     missing=0, coin_items=0, looked_by_half=1), **change)


def rows(**changes):
    """Three streams a size, alike but for the changes to one arm, to one size of it, or to one stream."""
    def own(n, i, arm):
        supply = dict(arrival=2000, fine=2000) if arm == "supplied" else {}
        return {**supply, **changes.get(arm, {}), **changes.get(f"{arm}_{n}", {}), **changes.get(f"{arm}_{n}_{i}", {})}
    return [row(n, i, arm, **own(n, i, arm)) for n in (64, 16) for arm in s.settings["arms"] for i in range(3)]


def second(own):
    """The independent check's judgement of the same rows."""
    data = {(n, arm): [None if r["failed_at"] is not None else r for r in own if (r["drawers"], r["arm"]) == (n, arm)]
            for n in (16, 64) for arm in check.arms}
    return check.judge(data, s.climb.pins, s.settings["margin"])


class Study(unittest.TestCase):
    def test_seeds(self):
        s.check_seeds(s.settings["choose"], s.report)
        for n, seed in ((64, 20031), (64, 20191), (16, 20201)):
            with self.assertRaisesRegex(ValueError, "MISMATCH seed", msg="MISMATCH seeds"):
                s.check_seeds(s.settings["choose"], {**s.report, n: [seed, *s.report[n][1:]]})

    def test_arms(self):
        for n in (16, 64):
            jobs = s.arms(n, 1)
            old = s.found.arms(n, 1)
            self.assertEqual(list(jobs), list(s.settings["arms"]), "MISMATCH arms")
            self.assertEqual(jobs["keep"], [*old["restart"], "after=10"], "MISMATCH keep")
            self.assertEqual(jobs["supplied"], [*old["supplied-new"], "heads=restart", "after=10"], "MISMATCH supplied")
            self.assertEqual([w for w in jobs["restart"] if w != "fits=restart"], jobs["keep"], "MISMATCH one difference")
            self.assertEqual(jobs["restart"].count("fits=restart"), 1, "MISMATCH restart")

    def test_split(self):
        def both(a, b, says=None):
            for name, f in (("study", s.split), ("check", check.agree)):
                if says is None:
                    yield f(a, b)
                else:
                    with self.assertRaisesRegex(ValueError, "MISMATCH " + says, msg=f"MISMATCH {name} accepted {says}"):
                        f(a, b)

        def later(at=1000, value=.1, **more):
            r = run(events=((5000, 3, 0, .5), (31000, 9, 1, .4)), **more)
            r["blocks"] = [[b[0], value if b[0] == at else b[1], *b[2:]] for b in r["blocks"]]
            return r

        self.assertEqual([*both(run(), run())], [None, None], "MISMATCH same clocks")
        self.assertEqual([*both(run(), later())], [30000, 30000], "MISMATCH split")
        # Another share alone changes nothing that heads or items could see.
        self.assertEqual([*both(run(), run(events=((5000, 3, 0, .5), (30000, 9, 1, .3))))], [None, None], "MISMATCH share")
        self.assertEqual([*both(run(), later(40000, .3))], [30000, 30000], "MISMATCH late block")
        for a, b, says in ((run(), run(events=((5000, 3, 0, .6), (30000, 9, 1, .4))), "first"),
                           (run(), run(events=((4000, 3, 0, .5), (30000, 9, 1, .4))), "first"),
                           (run(), run(events=()), "first"), (run(events=()), run(), "first"),
                           (run(), later(20000, .3), "early"), (run(), later(after=[[5000, .1, 0, 0, .3]]), "early"),
                           (run(), run(final=[60000, .2]), "early"), (run(), run(selection=.3), "early"),
                           (run(), run(items=[2]), "early")):
            list(both(a, b, says))
        with self.assertRaisesRegex(ValueError, "MISMATCH clocks", msg="MISMATCH idle clocks"):
            s.split(run(events=(), test_fits=1), run(events=(), test_fits=2))

    def test_matches(self):
        # Handle, outcome 0. The first pull is history. Two items arrive at 4 and one at 7.
        data = bytes(2*h for h in (0, 0, 1, 0, 2, 0, 2, 2, 3))
        r = dict(growth=dict(events=[[4, 0, 0, .1, None], [4, 1, 1, .1, None], [7, 2, 2, .1, None]], remaining=[[3, 0, None]]),
                 test_fits=7)
        self.assertEqual(s.match_rows(data, r), {0: dict(since=2, matches=2), 1: dict(since=1, matches=1), 2: dict(since=2, matches=3)},
                         "MISMATCH matches")
        self.assertEqual(check.matches(data, r), 7, "MISMATCH check matches")
        with self.assertRaisesRegex(ValueError, "MISMATCH matches", msg="MISMATCH accepted matches"):
            s.match_rows(data, dict(r, test_fits=8))

    def test_row(self):
        n, parts = 16, list(s.layout["layout"](16, 4))
        items = [dict(host=pulls[0], born=1000*(i+1), looked=1000*(i+1)+500) for i, (kind, pulls) in enumerate(parts) if kind != "coin"]
        items += [dict(host=1, born=2000, looked=2100), dict(host=31, born=9000, looked=None)]
        for v in items:
            v.update(watched=1, trained=5, true=[], selected=[], line=[0, 1])
        r = dict(failed=None, items=items, blocks=[[at, .001] for at in (1000, 2000, 4000)], T=1000, fine=1000, selection=.1,
                 final=[0, .001, 0, 0, 0, 0, [.001]*len(parts), [[v["host"], v["born"], 1, .001] for v in items]],
                 after=[[2000, .1, 0, 0, .2], [1500, .1, 0, 0, .9], [9000, .1, 0, 0, .4]], test_fits=77, processor_seconds=1,
                 growth=dict(events=[[v["born"], v["host"], 0, .1, None] for v in items], refused=0, full_checks=0))

        def rows(r):
            own = [dict(v, since=2) for v in s.found.item_rows(n, 1, "keep", r)]
            return s.seed_row(n, 1, "keep", r, own, s.found.cause_rows(n, 1, "keep", r, own), 2000)
        out, plain = rows(r), check.read(n, r, s.climb.pins[n])
        want = dict(copies=1, coin_items=1, missing=0, all_found=6000, all_looked=6500, looked_by_half=1, steps=7, first_step=1000,
                    last_step=9000, gap=1000, since=2, admitted_coin=(.2+.4)/2, split=2000)
        self.assertEqual({k: out[k] for k in want}, want, "MISMATCH row")
        self.assertEqual({k: out[k] for k in plain}, plain, "MISMATCH check row")
        # An item that never looked leaves its cause without a time, and so does a cause without an item.
        items[5]["looked"] = None
        self.assertEqual((rows(r)["all_found"], rows(r)["all_looked"]), (6000, None), "MISMATCH cause without a look")
        self.assertIsNone(check.read(n, r, s.climb.pins[n])["all_looked"], "MISMATCH check look")
        lost = dict(r, items=[v for v in items if v["host"] != parts[5][1][0]])
        out = rows(lost)
        self.assertEqual((out["missing"], out["all_found"], out["all_looked"]), (1, None, None), "MISMATCH missing cause")
        self.assertEqual([check.read(n, lost, s.climb.pins[n])[k] for k in ("missing", "all_found", "all_looked")], [1, None, None],
                         "MISMATCH check missing")

    def test_differences(self):
        own = [row(16, i, arm, copies=c) for arm, cs in (("keep", (4, 6, 8, None)), ("restart", (3, 6, 4, 9))) for i, c in enumerate(cs)]
        out = next(d for d in s.difference_rows(16, own) if d["measure"] == "copies")
        self.assertEqual([out[k] for k in ("pairs", "keep", "lower", "equal", "higher")], [3, 6, 2, 1, 0], "MISMATCH signs")
        self.assertAlmostEqual(out["difference"], -5/3, 14, "MISMATCH difference")
        self.assertAlmostEqual(out["error"], ((13/3)/3)**.5, 14, "MISMATCH standard error")

    def test_verdict(self):
        def winner(**changes):
            own = rows(**changes)
            out = s.verdict(own)
            again = second(own)
            self.assertTrue(check.agrees(again, json.loads(json.dumps(out))), f"MISMATCH two verdicts on {changes}")
            return out

        fewer, sooner, pin = dict(copies=17), dict(fine=3500), float(max(s.climb.pins.values()))
        self.assertEqual(winner()["winner"], "keep", "MISMATCH default")
        for good in (fewer, sooner, dict(copies=17, fine=3500), dict(copies=17, fine=4300), dict(fine=3500, copies=22)):
            self.assertEqual(winner(restart=good)["winner"], "restart", f"MISMATCH clearly better {good}")
        # Both sizes together: a gain at one can carry a smaller one at the other.
        # It may leave the other as it was, or a little higher on fewer streams and within a tenth.
        for others, name in (((19, 19, 19), "restart"), ((20, 20, 20), "restart"), ((20, 20, 22), "restart"), ((21, 21, 21), "keep"),
                             ((20, 20, 28), "keep")):
            for one, other in ((16, 64), (64, 16)):
                own = {f"restart_{other}_{i}": dict(copies=c) for i, c in enumerate(others)}
                self.assertEqual(winner(**{f"restart_{one}": dict(copies=12)}, **own)["winner"], name, f"MISMATCH together {others}")
        for line, change in (("gain", dict(copies=19)), ("gain", dict(fine=3700)), ("gain", dict(copies=17, fine=4500)),
                             ("gain", dict(fine=3500, copies=23)), ("causes", dict(fewer, missing=1)), ("coins", dict(fewer, coin_items=1)),
                             ("error", dict(fewer, D=.00201)), ("conditions", dict(fewer, D=pin*1.05)), ("conditions", dict(fewer, below=0, D=pin*1.05)),
                             ("arrivals", dict(fewer, fine=None)), ("no_later", dict(fewer, arrival=8000))):
            for where in ("restart", "restart_16", "restart_64"):
                changes = {"restart": fewer, where: change} if line != "gain" else {"restart": change}
                out = winner(**changes)
                self.assertEqual((out["winner"], out["checks"][line]), ("keep", False), f"MISMATCH line {line} {change} {where}")
        # A lower error at one size may not hide one more than a tenth higher at the other.
        self.assertFalse(winner(restart=fewer, restart_16=dict(D=.0015, copies=17), restart_64=dict(D=.00221, copies=17))["checks"]["error"], "MISMATCH one size")
        self.assertTrue(winner(restart_16=dict(D=.0018, copies=17), restart_64=dict(D=.00215, copies=17))["checks"]["error"], "MISMATCH error together")
        # A single large change does not make a gain where as many streams go the other way.
        one = {f"restart_{n}_{i}": dict(copies=c) for n in (16, 64) for i, c in ((0, 2), (1, 21))}
        self.assertFalse(winner(**one)["checks"]["gain"], "MISMATCH one stream")
        # Without any copies the arrival can still decide, and a first copy is no gain.
        none = dict(keep=dict(copies=0), restart=dict(copies=0))
        self.assertEqual(winner(**none)["overall"]["copies"], 1, "MISMATCH no copies")
        self.assertEqual(winner(keep=dict(copies=0), restart=dict(fine=3500, copies=0))["winner"], "restart", "MISMATCH arrival without copies")
        self.assertEqual(winner(keep=dict(copies=0), restart=dict(fine=3500))["winner"], "keep", "MISMATCH copies from none")
        self.assertEqual(winner(restart=dict(copies=0))["winner"], "restart", "MISMATCH copies gone")
        # The limit of twice the supplied time binds even where today's clock misses it.
        self.assertFalse(winner(keep=dict(arrival=8000), restart=dict(fewer, arrival=8000))["checks"]["no_later"], "MISMATCH twice")
        self.assertFalse(winner(restart=fewer, supplied=dict(D=pin*1.05, below=0))["checks"]["conditions"], "MISMATCH supply")
        self.assertEqual(winner(restart=fewer, restart_16_1=dict(failed_at=5))["checks"], dict(runs=False), "MISMATCH failed run")
        for name in ("keep", "supplied"):
            for judge in (s.verdict, second):
                with self.assertRaisesRegex(ValueError, "MISMATCH failed", msg=f"MISMATCH accepted failed {name}"):
                    judge(rows(**{f"{name}_64_2": dict(failed_at=5)}))


class Check(unittest.TestCase):
    def test_causes(self):
        for n in (16, 64):
            owner = s.found.owners(n)
            kinds = [k for k, _ in s.layout["layout"](n, 4)]
            self.assertEqual([check.cause(n, a) for a in range(2*n)],
                             [None if kinds[owner[a]] == "coin" else owner[a] for a in range(2*n)], "MISMATCH check causes")

    def test_arrival(self):
        r = dict(failed=None, blocks=[[1000, .001]], T=1000, fine=1000, final=[0, .001], items=[])
        check.read(16, r, s.climb.pins[16])
        for change in (dict(T=2000), dict(fine=None)):
            with self.assertRaisesRegex(ValueError, "MISMATCH arrival", msg="MISMATCH check accepted arrival"):
                check.read(16, {**r, **change}, s.climb.pins[16])

    def test_commands(self):
        keep, restart = (s.arms(16, 1)[k] for k in ("keep", "restart"))
        check.one_setting(keep, restart)
        for a, b in ((keep, keep), (restart, restart), (keep, [*restart, "fits=restart"]), (keep, [*restart, "look=7"])):
            with self.assertRaisesRegex(ValueError, "MISMATCH commands", msg="MISMATCH check accepted commands"):
                check.one_setting(a, b)
        with self.assertRaisesRegex(ValueError, "MISMATCH stream command", msg="MISMATCH check ran a saved command"):
            check.pulls(16, 1, dict(command=["true"], sha256=""))

    def test_compare(self):
        saved = dict(drawers="16", seed="1", arm="keep", copies="3", all_found="", D="0.1")
        check.compare(saved, dict(copies=3, all_found=None, D=.1))
        for own, says in ((dict(copies=4, D=.1), "copies"), (dict(copies=3), "D.* unread")):
            with self.assertRaisesRegex(ValueError, f"MISMATCH .*{says}", msg="MISMATCH check accepted a table"):
                check.compare(saved, own)

    def test_columns(self):
        """A change in any column of a recorded row is refused, blank ones included."""
        stream = check.pulls(16, 20031, json.loads(Path("runs/e2-clock/choose/16-20031/stream.json").read_text())["result"])
        with open("runs/e2-clock/choose-seeds.csv", newline="") as f:
            rows = [r for r in csv.DictReader(f) if (r["drawers"], r["seed"]) == ("16", "20031")]
        self.assertEqual([r["arm"] for r in rows], list(check.arms), "MISMATCH recorded rows")
        for row in rows:
            r = json.loads(Path(f"runs/e2-clock/choose/16-20031/{row['arm']}.json").read_text())["result"]
            own = check.columns(16, row["arm"], r, s.climb.pins[16], stream, int(row["split"]) if row["split"] else None)
            check.compare(row, own)
            for k in [k for k in row if k not in check.names] + ["new"]:
                with self.assertRaisesRegex(ValueError, "MISMATCH", msg=f"MISMATCH check accepted {k} of {row['arm']}"):
                    check.compare({**row, k: "9e9"}, own)
        failed = {k: "" for k in rows[0]} | dict(drawers="16", seed="1", arm="keep", failed_at="7")
        own = check.columns(16, "keep", dict(failed=7), s.climb.pins[16], b"", None)
        check.compare(failed, own)
        for k in ("failed_at", "D"):
            with self.assertRaisesRegex(ValueError, "MISMATCH", msg=f"MISMATCH check accepted {k} of a failed run"):
                check.compare({**failed, k: "8"}, own)


if __name__ == "__main__":
    unittest.main()
