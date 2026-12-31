"""Exact fixtures only. Learners run on streams of a few thousand pulls to compare one
command with another, never to judge an error. No output files."""
import copy
from fractions import Fraction
import json
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

import check
import study as s

SQUARES = ["update=squares:0:value", "group=evidence:0.001:A/8"]
LOOKS = ("look", "touched", "weights")
STEPS = 24000


def learn(source, *words, look=40):
    if not hasattr(learn, "data"):
        learn.data = subprocess.check_output([s.e2["exe"], "--generate", "16", "4", "20031", str(STEPS)])
    words = [*words, f"look={look}"] if SQUARES[0] in words else words
    command = [s.e2["exe"], "16", "4", "20031", str(STEPS), source, "fixed", "32", "visits", "pair", "0.1",
               s.e2["pins"]()[16], *words]
    return subprocess.run(command, input=learn.data, capture_output=True)


def result(*args, **kwargs):
    out = learn(*args, **kwargs)
    if out.returncode:
        raise ValueError(out.stderr.decode())
    r = json.loads(out.stdout)
    return {k: v for k, v in r.items() if k not in ("processor_seconds", "steps_per_second", "peak_heap_bytes")}


def blocks_until(r, step):
    return [b for b in r["blocks"] if b[0] + s.block <= step]


class Driver(unittest.TestCase):
    def test_refusals(self):
        for words in ([*SQUARES, "heads=today"], [*SQUARES, "heads="], [*SQUARES, "heads=look", "heads=look"],
                      [*SQUARES, "after=0"], [*SQUARES, "after=7"], [*SQUARES, "after=5", "after=5"]):
            self.assertIn(b"Invalid_argument", learn("supplied", *words).stderr, f"MISMATCH accepted {words}")
        for rule in LOOKS:
            self.assertIn(b"never look", learn("supplied", "update=pairs", f"heads={rule}").stderr,
                          f"MISMATCH accepted {rule} for items that never look")

    def test_blocks(self):
        # 13,454 is a checkpoint, so its block is scored twice. The last admission has no whole block.
        words = [*SQUARES, "schedule=0@0,16@8001,17@13454,20@13454,18@20000"]
        plain, scored = result("scheduled", *words), result("scheduled", *words, "after=1")
        after = scored.pop("after")
        self.assertEqual(plain, scored, "MISMATCH scoring changes the learner")
        looked = [v["looked"] for v in plain["items"] if v["looked"]]
        self.assertTrue(any(at + s.block <= STEPS for at in looked), "MISMATCH fixture without looks")
        whole = sorted(at for at in {8001, 13454, *looked} if at + s.block <= STEPS)
        self.assertEqual([b[0] for b in after], whole, "MISMATCH starts of blocks")
        both, = (b for b in after if b[0] == 13454)
        usual, = (b for b in plain["blocks"] if b[0] == 13454)
        self.assertEqual(both[1], usual[1], "MISMATCH error after an admission")
        kinds = [k for k, _ in s.layout["layout"](16, 4)]
        for value, kind in zip(both[2:], s.found.kinds):
            own = [d for d, k in zip(usual[6], kinds) if k == kind]
            self.assertAlmostEqual(value, sum(own)/len(own), 14, f"MISMATCH error of {kind}")
        sparse = result("scheduled", *words, "after=10").pop("after")
        self.assertEqual([b[0] for b in sparse], whole, "MISMATCH starts of sparse blocks")
        for full, few in zip(after, sparse):
            for a, b in zip(full[1:], few[1:]):
                self.assertTrue(a != b and abs(a-b) < .05*a, "MISMATCH sparse errors")

    def test_rules(self):
        # The second item is admitted after 1,000 pulls, before either looks.
        words = [*SQUARES, "schedule=16@0,0@1000", "after=1"]
        runs = {rule: result("scheduled", *words, *([] if rule == "today" else [f"heads={rule}"]), look=400)
                for rule in s.settings["rules"]}
        first = min(v["looked"] for v in runs["today"]["items"])
        early = {rule: blocks_until(r, first) for rule, r in runs.items()}
        self.assertNotEqual(early["restart"], early["today"], "MISMATCH fixture without a head that changes early")
        for rule in LOOKS:
            self.assertEqual(early[rule], early["today"], f"MISMATCH early {rule}")
        # Only what the heads answered counts, not what they store.
        self.assertEqual(len({json.dumps([r["blocks"], r["final"]]) for r in runs.values()}), 5, "MISMATCH two rules alike")
        for r in runs.values():
            self.assertEqual(r["items"], runs["today"]["items"], "MISMATCH items")
        # Its own clocks double what a head keeps beside its weights.
        self.assertEqual(runs["weights"]["head_auxiliary"], 2*runs["today"]["head_auxiliary"], "MISMATCH clocks")

    def test_slots(self):
        # The same two items in either order. A clock must belong to its own item's weight.
        ends = [result("scheduled", *SQUARES, "heads=weights", f"schedule={hosts}")["final"][1] for hosts in ("0@0,16@0", "16@0,0@0")]
        self.assertAlmostEqual(*ends, 12, "MISMATCH order of items")

    def test_touched(self):
        # Only the heads of drawer 16 may change. No other cause's error can move.
        words = [*SQUARES, "schedule=16@0"]
        today, touched, every = (result("scheduled", *words, *w, look=400) for w in ([], ["heads=touched"], ["heads=look"]))
        item, = today["items"]
        self.assertEqual(item["selected"], [16, 17], "MISMATCH fixture grouping")
        part = s.found.owners(16)[16]
        old, new, all_heads = (r["final"][6] for r in (today, touched, every))
        self.assertNotEqual(new[part], old[part], "MISMATCH touched without effect")
        self.assertEqual(new[part], all_heads[part], "MISMATCH own heads")
        self.assertEqual(new[:part] + new[part+1:], old[:part] + old[part+1:], "MISMATCH other heads moved")


def run(events=(5,), looked=(9,), blocks=((1, .5), (30000, .4)), **more):
    return dict(dict(failed=None, growth=dict(events=[[at, 0, 0, .1, None] for at in events]), source_updates=1, test_fits=1,
                     items=[dict(looked=at) for at in looked], blocks=[[at, d, 0, 0, 0, 0, [], [[0, 1, 2, .1]]] for at, d in blocks],
                     final=[9, .1, 0, 0, 0, 0, [], [[0, 1, 2, .1]]]), **more)


def arm(n, source, rule, **change):
    return dict(dict(drawers=n, arm=f"{source}-{rule}", seeds=3, failed=0, D=.001, below=3, arrivals=3, fine_arrivals=3,
                     median_arrival=2000, median_fine=1500, second_half=.004), **change)


def table(**changes):
    """Every arm alike, apart from the changes to the named ones."""
    return [arm(n, source, rule, **changes.get(f"{source}_{rule}", {}), **changes.get(f"{source}_{rule}_{n}", {}))
            for n in (64, 16) for source in s.sources for rule in s.settings["rules"]]


class Study(unittest.TestCase):
    def test_seeds(self):
        s.check_seeds(s.settings["choose"], s.report)
        for n, seed in ((64, 20031), (64, 20181), (16, 20201)):
            with self.assertRaisesRegex(ValueError, "MISMATCH seed", msg="MISMATCH seeds"):
                s.check_seeds(s.settings["choose"], {**s.report, n: [seed, *s.report[n][1:]]})

    def test_arms(self):
        jobs = s.arms(64, 1, ["today", "touched"])
        self.assertEqual(list(jobs), ["found-today", "found-touched", "supplied-today", "supplied-touched"], "MISMATCH arms")
        self.assertEqual(jobs["found-today"][:-1], s.found.arms(64, 1)["found-new"], "MISMATCH today")
        self.assertEqual(jobs["supplied-today"][:-1], s.found.arms(64, 1)["supplied-new"], "MISMATCH supplied")
        self.assertEqual(jobs["found-touched"][-2:], ["heads=touched", "after=10"], "MISMATCH rule")

    def test_same(self):
        good = {"found-today": run(events=(15000,), looked=(20000,)), "found-restart": run(events=(15000,), looked=(20000,))}
        s.same(good)
        late = copy.deepcopy(good)
        late["found-restart"]["blocks"][1][1] = .3
        s.same(late)
        def spoil(change):
            bad = copy.deepcopy(good)
            change(bad["found-restart"])
            return bad
        for name, change, says in (
                ("admission", lambda r: r["growth"]["events"][0].__setitem__(0, 16000), "items"),
                ("look", lambda r: r["items"][0].update(looked=21000), "items"),
                ("labels", lambda r: r.update(source_updates=2), "items"),
                ("item error", lambda r: r["blocks"][1][7][0].__setitem__(3, .2), "items"),
                ("final item error", lambda r: r["final"][7][0].__setitem__(3, .2), "items"),
                ("early head", lambda r: r["blocks"][0].__setitem__(1, .3), "early")):
            with self.assertRaisesRegex(ValueError, "MISMATCH " + says, msg=f"MISMATCH accepted {name}"):
                s.same(spoil(change))
        idle = {"supplied-today": run(events=(0,)), "supplied-restart": run(events=(0,), selection=2)}
        with self.assertRaisesRegex(ValueError, "MISMATCH idle", msg="MISMATCH accepted idle"):
            s.same(idle)
        s.same({"supplied-today": run(looked=(None,), head_auxiliary=1), "supplied-weights": run(looked=(None,), head_auxiliary=2)})

    def test_plain(self):
        self.assertEqual(s.plain(run(ocaml="5.5.1", after=[])), s.plain(run(ocaml="5.4.0")), "MISMATCH compiler")
        self.assertNotEqual(s.plain(run()), s.plain(run(events=(6,))), "MISMATCH plain")

    def test_after(self):
        r = run(events=(0, 5000, 5000, 12000), looked=(12000, 14000, None), after=[[at, 1, 2, 3, 4] for at in (5000, 12000, 14000)])
        rows = s.after_rows(16, 1, "a", r)
        self.assertEqual([(b["at"], b["admitted"], b["looked"], b["others"], b["coin"]) for b in rows],
                         [(5000, 2, 0, 2, 4), (12000, 1, 1, 1, 4), (14000, 0, 1, 0, 4)], "MISMATCH after")
        r["after"].pop()
        with self.assertRaisesRegex(ValueError, "MISMATCH blocks", msg="MISMATCH lost block"):
            s.after_rows(16, 1, "a", r)

    def test_verdict(self):
        def passes(**changes):
            return s.verdict(16, table(**changes), "look")["passes"]
        self.assertTrue(passes(), "MISMATCH verdict")
        pin = float(s.climb.pins[16])
        for source in s.sources:
            for change in (dict(D=pin*1.0001), dict(below=1), dict(arrivals=1), dict(failed=1)):
                self.assertFalse(passes(**{f"{source}_look": change}), f"MISMATCH verdict {source} {change}")
        self.assertFalse(passes(supplied_look=dict(median_arrival=2001)), "MISMATCH later supplied")
        self.assertTrue(passes(supplied_today=dict(median_arrival=None)), "MISMATCH supplied without today's arrival")
        # A summary with a failed run has no medians.
        failed = table(supplied_today=dict(failed=1))
        for row in failed:
            if row["failed"]:
                del row["median_arrival"], row["median_fine"]
        for refused in (lambda: s.verdict(16, failed, "look"), lambda: s.choose(failed)):
            with self.assertRaisesRegex(ValueError, "MISMATCH failed baseline", msg="MISMATCH accepted a failed baseline"):
                refused()

    def test_choice(self):
        def winner(**changes):
            return s.choose(table(**changes))
        good = dict(second_half=.0035)
        self.assertEqual(winner()["winner"], "restart", "MISMATCH default")
        self.assertEqual(winner(found_touched=good)["winner"], "touched", "MISMATCH clearly better")
        self.assertEqual(winner(found_touched=good)["rules"], ["today", "restart", "touched"], "MISMATCH reported")
        for name, change in (("margin", dict(second_half=.0037)), ("final", dict(good, D=.00111)), ("fine", dict(good, median_fine=1501)),
                             ("lost", dict(good, fine_arrivals=2)), ("lost doubling", dict(good, arrivals=2))):
            out = winner(found_touched=change)
            self.assertEqual(out["winner"], "restart", f"MISMATCH choice {name}")
            self.assertEqual(out["rules"][2], "touched", "MISMATCH comparator")
        # One size alone may not get worse by more than the margin, however good the other.
        self.assertEqual(winner(found_look_16=dict(second_half=.0045), found_look_64=dict(second_half=.001))["winner"], "restart",
                         "MISMATCH one size")
        # A more complicated rule has to beat the simpler winner, not the restart.
        self.assertEqual(winner(found_look=good, found_weights=dict(second_half=.0033))["winner"], "look", "MISMATCH order")
        # An ineligible rule cannot win, and without the restart the next one leads.
        self.assertEqual(winner(found_touched=good, supplied_touched_64=dict(median_arrival=4000))["winner"], "restart", "MISMATCH eligible")
        self.assertEqual(winner(found_restart=dict(arrivals=1))["winner"], "look", "MISMATCH restart ineligible")
        none = winner(**{f"found_{r}": dict(arrivals=1) for r in s.candidates})
        self.assertEqual((none["winner"], none["eligible"]), ("restart", []), "MISMATCH none eligible")

    def test_ratios(self):
        rows = [dict(drawers=16, seed=seed, arm=f"{source}-look", arrival=at, fine=at) for source, times in
                (("found", (4000, 4001, None, 2000)), ("supplied", (2000, 2000, 2000, None))) for seed, at in enumerate(times)]
        out = next(s.ratio_rows(16, "look", rows))
        self.assertEqual((out["found_arrivals"], out["supplied_arrivals"], out["joint"], out["within_twice"], out["ratio_of_medians"]),
                         (3, 3, 2, 1, 2.0), "MISMATCH twice")

    def test_summary(self):
        row = dict(drawers=16, seed=1, arm="a", failed_at=None, D=1.0, arrival=5, fine=None)
        out = s.summarise([row, dict(row, seed=2, arrival=None), dict(row, seed=3, arrival=8)])
        self.assertEqual((out["arrivals"], out["median_arrival"], out["median_fine"]), (2, 6.5, None), "MISMATCH medians")


class Saved(unittest.TestCase):
    def test_gate(self):
        """Modules that this study uses changed since its choice, so no run may start."""
        def git(*args):
            return "" if args[0] == "status" else s.e2["git"](*args)

        real, saved, asked = subprocess.check_output, s.climb.recovery["saved"], []

        def output(command, **options):
            # The compiler of the choice, so that the modules decide on every other one too.
            return "5.5.1\n" if command == ["ocamlc", "-version"] else real(command, **options)

        def noted(*args):
            asked[:] = args
            return saved(*args)

        with (patch.object(subprocess, "check_output", output), patch.object(s, "git", git), patch.dict(saved.__globals__, git=git), patch.dict(s.climb.recovery, saved=noted),
              patch("sys.argv", ["study.py", "--phase", "report"]),
              patch.object(s.climb, "batch", side_effect=AssertionError("MISMATCH a run started on an old choice")),
              self.assertRaisesRegex(ValueError, "MISMATCH choice from the code at .*lib/growth.ml", msg="MISMATCH accepted an old choice") as refusal):
            s.main()
        self.assertNotIn("lib/drawer", str(refusal.exception), "MISMATCH named a module that the study does not use")
        selection, inputs, compiler = asked
        made = str(refusal.exception).split("the code at ")[1].split(",")[0]
        self.assertEqual(s.digest([git("ls-tree", "-r", made, "--", *inputs), compiler]), json.loads(selection.read_text())["code"], "MISMATCH named a commit without the choice's code")


class Check(unittest.TestCase):
    pin = Fraction(1, 100)

    def test_pins(self):
        text = Path("reference/expected.txt").read_text()
        pins = check.pins(text)
        self.assertEqual({n: pins[n] for n in s.climb.pins}, s.climb.pins, "MISMATCH check pins")
        self.assertEqual(set(pins), {16, 64, 256}, "MISMATCH sizes of the check pins")
        self.assertEqual(check.pins(text.replace("\n", "  # a = b\n")), pins, "MISMATCH a comment after a pin")

    def test_agrees(self):
        step = dict(rule="look", overall=1.02, second_half={16: 1.0, 64: 1.04}, checks=dict(lower=False))
        saved = json.loads(json.dumps(step))
        self.assertTrue(check.agrees([step], [saved]), "MISMATCH check agrees")
        for change in (dict(overall=1.03), dict(second_half={"16": 1.0, "64": 1.05}), dict(checks=dict(lower=True)),
                       dict(second_half={"16": 1.0}), dict(rule="touched")):
            self.assertFalse(check.agrees([step], [{**saved, **change}]), f"MISMATCH check accepted {change}")
        self.assertFalse(check.agrees([step], []), "MISMATCH check accepted a lost comparison")

    def test_reported(self):
        data = {(n, "found", rule): [(.001, second, 1, 1)]*2 for n in (16, 64)
                for rule, second in zip(check.order, (.001, .004, .002, .003))}
        self.assertEqual(check.reported(data, "restart"), ["today", "restart", "touched"], "MISMATCH check rival")
        self.assertEqual(check.reported(data, "look"), ["today", "restart", "look"], "MISMATCH check winner")
        data[16, "found", "touched"][0] = None
        self.assertEqual(check.reported(data, "restart")[2], "weights", "MISMATCH check failed rival")

    def test_arrival(self):
        for errors, expected in (((.02, .001, .001), 2000), ((.001, .01, .001), 4000), ((.001, .001, .02), None), ((0, 0, 0), 1000)):
            blocks = [[at, d] for at, d in zip((1000, 2000, 4000), errors)]
            self.assertEqual(check.arrives(blocks, self.pin), expected, "MISMATCH check arrival")
        self.assertEqual([b[0] for b in check.doubling([[at] for at in (1000, 1189, 2000, 3000, 4000, 6000)])], [1000, 2000, 4000],
                         "MISMATCH check grid")

    def test_saved(self):
        r = dict(failed=None, blocks=[[1000, .001]], T=1000, fine=1000, final=[0, .001], selection=.002,
                 growth=dict(events=[[0], [3000]]), items=[dict(looked=4000), dict(looked=None)], after=[[3000], [4000]])
        self.assertEqual(check.read("a", 16, r, self.pin), (.001, .002, 1000, 1000), "MISMATCH check read")
        for change in (dict(T=2000), dict(fine=None), dict(after=[[3000]])):
            with self.assertRaisesRegex(ValueError, "MISMATCH", msg=f"MISMATCH check accepted {change}"):
                check.read("a", 16, {**r, **change}, self.pin)

    def test_quiet(self):
        def arm(ordinary, after, final=.4, second=.6, events=((0,), (12000,))):
            return dict(growth=dict(events=events), items=[dict(looked=30000), dict(looked=None)], selection=second,
                        blocks=[[1000, ordinary], [25000, .5]], after=[[12000, after], [25000, .5]], final=[40000, final])
        today = arm(.1, .2)
        check.quiet("a", "look", arm(.1, .2), today)
        # After the admission at 12,000 the restart may differ, and a look rule may not yet.
        check.quiet("a", "restart", arm(.1, .3), today)
        check.quiet("a", "restart", arm(.1, .2, .3, .5), today)
        # Items supplied at the start never restart a head, so nothing may differ.
        supplied = arm(.1, .2, events=((0,),))
        for bad in (arm(.1, .2, final=.3, events=((0,),)), arm(.1, .2, second=.5, events=((0,),))):
            with self.assertRaisesRegex(ValueError, "MISMATCH early", msg="MISMATCH check accepted an idle rule that acts"):
                check.quiet("a", "restart", bad, supplied)
        for rule, bad in (("look", arm(.1, .3)), ("look", arm(.3, .2)), ("restart", arm(.3, .2))):
            with self.assertRaisesRegex(ValueError, "MISMATCH early", msg=f"MISMATCH check accepted early {rule}"):
                check.quiet("a", rule, bad, today)

    def test_choice(self):
        # The same cases as the study's own rule: error, second half, both arrivals.
        def data(**changes):
            return {(n, source, rule): [changes.get(f"{source}_{rule}", (.001, .004, 2000, 1500))]*3
                    for n in (16, 64) for source in s.sources for rule in ("today", *check.order)}
        def pick(**changes):
            d = data(**changes)
            verdicts = {n: {r: check.judge(d, n, r, self.pin) for r in check.order} for n in (16, 64)}
            return check.winner(d, verdicts, .1)[0]
        self.assertEqual(pick(), "restart", "MISMATCH check default")
        self.assertEqual(pick(found_touched=(.001, .0035, 2000, 1500)), "touched", "MISMATCH check better")
        for bad in ((.001, .0037, 2000, 1500), (.00111, .0035, 2000, 1500), (.001, .0035, 2000, 1501), (.02, .0035, 2000, 1500), None):
            self.assertEqual(pick(found_touched=bad), "restart", f"MISMATCH check choice {bad}")
        self.assertEqual(pick(found_touched=(.001, .0035, 2000, 1500), supplied_touched=(.001, .004, 2001, 1500)), "restart",
                         "MISMATCH check supplied")


if __name__ == "__main__":
    unittest.main()
