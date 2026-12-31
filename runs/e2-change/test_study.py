"""Exact fixtures only. Learners run on short streams to compare one command with another,
never to judge an error. Every file goes to a folder that is removed again. Four learners run
side by side at most."""
from concurrent.futures import ThreadPoolExecutor
import copy
import csv
import itertools
import json
from pathlib import Path
import random
import runpy
import subprocess
import unittest
from unittest import mock

import check
import groups
import looks
import study as s
import tables as t

# Long enough for some items to have looked at the change and for stale ones to go after it.
BEFORE, AFTER = 80000, 120000
second = Path("_build/default/test/clocks/clocks.exe")
MACHINE = ("processor_seconds", "steps_per_second", "peak_heap_bytes")


def built(*programs):
    """Refuse to start a class of tests without the programs that it runs."""
    missing = [str(p) for p in programs if not Path(p).is_file()]
    if missing:
        raise FileNotFoundError(f"MISMATCH build first: dune build {' '.join(p.removeprefix('_build/default/') for p in missing)}")


def refuses(test, says, f, *args):
    with test.assertRaisesRegex(ValueError, "MISMATCH " + says, msg=f"MISMATCH accepted {says}"):
        f(*args)


def both(*times):
    """The verdict on one source by each script. Times are lists of thirty."""
    arms = {f"found-{name}": dict(source="found", start="fresh" if name == "fresh" else "kept") for name in ("kept", "fresh", "deleted", "weeded")}
    arms["found-weeded"]["words"] = "stale=remove"
    earlier, *later = times
    after = dict(zip(arms, later))
    before = {name: earlier for name in after if name != "found-fresh"}
    saved = dict(t.arms)
    t.arms.clear()
    t.arms.update({name: arms[name] for name in after})
    try:
        one = t.decide(*({k: dict(enumerate(v)) for k, v in own.items()} for own in (before, after)))
    finally:
        t.arms.clear()
        t.arms.update(saved)
    two = check.judge(arms, before, after)
    if one != two:
        raise AssertionError(f"MISMATCH two verdicts on {times}: {one} {two}")
    return one


def runs(*parts):
    out = [time for count, time in parts for _ in range(count)]
    return out + [None]*(30 - len(out))


class Rule(unittest.TestCase):
    def says(self, kept, fresh, verdict, recovers="yes", earlier=runs((30, 1))):
        out = both(earlier, kept, fresh)["found-kept"]
        self.assertEqual((out["recovers"], out["against"]["found-fresh"]), (recovers, verdict), "MISMATCH rule")
        # The other way round it must say the opposite.
        back = both(earlier, fresh, kept)["found-kept"]["against"]["found-fresh"]
        self.assertEqual(back, dict(slower="faster", faster="slower").get(verdict, verdict), "MISMATCH rule turned round")

    def test_lead(self):
        self.says(runs((21, 3), (9, 1)), runs((30, 2)), "slower")
        self.says(runs((20, 3), (10, 1)), runs((30, 2)), "no clear difference")
        self.says(runs((12, 3), (18, 2)), runs((30, 2)), "slower")
        self.says(runs((11, 3), (19, 2)), runs((30, 2)), "no clear difference")
        self.says(runs((30, 2)), runs((30, 2)), "no clear difference")

    def test_misses(self):
        self.says(runs(), runs((20, 2)), "slower", "no")
        self.says(runs((10, 2)), runs((30, 2)), "slower", "no")
        self.says(runs((16, 2)), runs((30, 2)), "slower")
        self.says(runs(), runs((11, 2)), "no verdict", "no")
        self.says(runs(), runs(), "no verdict", "no")
        # Sixteen recoveries against fourteen, on streams of their own.
        self.says([1]*16 + [None]*14, [None]*8 + [1]*14 + [None]*8, "no verdict")

    def test_counts(self):
        for count, word in ((14, "no"), (15, "no verdict"), (16, "yes")):
            self.says(runs((count, 2)), runs((count, 2)), "no clear difference" if count == 16 else "no verdict", word)

    def test_gate(self):
        for count, judged in ((15, False), (16, True)):
            out = both(runs((count, 1)), runs((30, 3)), runs((30, 2)))
            self.assertEqual((out["found-kept"]["judged"], "against" in out["found-kept"]), (judged, judged), "MISMATCH gate")
            self.assertEqual(out["garbage collection"], "not shown to be the items" if judged else "undecided", "MISMATCH gate")

    def test_collection(self):
        slow, level, quick, never = runs((30, 3)), runs((30, 2)), runs((30, 1)), runs()
        for kept, fresh, deleted, word in ((slow, level, level, "first"), (slow, level, slow, "not shown to be the items"),
                                           (level, level, quick, "need not come first"), (quick, level, level, "what was built helps"),
                                           (never, never, level, "undecided"), (never, level, level, "first")):
            self.assertEqual(both(quick, kept, fresh, deleted)["garbage collection"], word, "MISMATCH collection")

    def test_enough(self):
        early, late, none = runs((30, 1)), runs((30, 2)), runs()
        for weeded, fresh, says in ((early, late, "yes"), (early, early, "yes"), (late, early, "no"), (none, none, "no"), (none, late, "no"),
                                    (runs((15, 1)), runs((15, 1)), "undecided"), (runs((16, 1)), runs((15, 1)), "undecided"),
                                    (runs((11, 2), (19, 1)), early, "yes"), (runs((12, 2), (18, 1)), early, "no")):
            out = both(early, late, fresh, early, weeded)
            self.assertEqual(out["found-weeded"]["enough"], says, "MISMATCH enough")
            self.assertNotIn("enough", out["found-deleted"], "MISMATCH enough")
        self.assertNotIn("enough", both(runs((15, 1)), late, late, early, early)["found-weeded"], "MISMATCH enough without a gate")

    def test_both_agree(self):
        rng = random.Random(1)
        for _ in range(500):
            both(*([rng.choice((None, 1, 2, 3)) for _ in range(30)] for _ in range(5)))

    def test_numbers(self):
        rule = s.settings["rule"]
        self.assertEqual([rule[k] for k in ("seeds", "most", "lead", "grid")], [30, 15, 12, "fine"], "MISMATCH numbers of the rule")
        refuses(self, "number of seeds", both, runs()[1:], runs(), runs())
        self.assertEqual((s.seeds("trial"), s.seeds("series")), ([20031, 20032, 20033], list(range(20241, 20271))), "MISMATCH seeds")
        with mock.patch.dict(s.arms):
            del s.arms["found-deleted"]
            refuses(self, "the series waits", s.seeds, "series")
        self.assertNotIn((64, "gru"), {(n, own["source"]) for n, _, arm in s.jobs("trial") for own in [s.arms[arm]]}, "MISMATCH cells at 64")


class World(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        built(s.exe)

    def places(self, n, seed):
        return json.loads(subprocess.check_output([str(s.exe), "--places", str(n), "4", str(seed)]))

    def test_layout(self):
        for n in s.sizes:
            for seed in range(5):
                places = self.places(n, seed)
                names, _, new = t.structure(n, places)
                self.assertEqual([names[new[2*d]] for d in range(n)], check.layout(n, places), "MISMATCH two layouts")
                self.assertAlmostEqual(t.mates(n, places), sum(sum(d//4 == e//4 and places[d]//4 == places[e]//4 for e in range(n//2)) - 1
                                                               for d in range(n//2))/(n//2))
        whole = [4, 5, 6, 7, 0, 1, 2, 3, *range(8, 16)]
        refuses(self, "an old group is whole", check.layout, 16, whole)
        refuses(self, "places", check.layout, 16, [0]*16)
        good = self.places(16, 1)
        still = [p if d < 8 else d for d, p in enumerate(good)]
        refuses(self, "drawers that changed places", check.layout, 16, still)

    def test_filter(self):
        """The closed form must notice a wrong place, a wrong moment and a wrong mark."""
        n, length = 16, 60000
        data = subprocess.check_output([str(s.exe), "--generate-change", "16", "4", "5", str(length), str(length)])
        places = self.places(n, 5)

        def strays(places, change):
            try:
                check.calm(check.filtered(n, places, data, change)[1])
            except ValueError as error:
                return str(error)
        self.assertIsNone(strays(places, length + 1), "MISMATCH the right filter")
        a, b = (next(d for d in range(8) if places[d] == p) for p in (0, 4))
        c, d = (next(d for d in range(8) if places[d] == p) for p in (0, 1))
        for i, j in ((a, b), (c, d)):
            wrong = list(places)
            wrong[i], wrong[j] = wrong[j], wrong[i]
            self.assertIn("MISMATCH", strays(wrong, length + 1) or "", "MISMATCH accepted a wrong place")
        self.assertIn("MISMATCH", strays(places, length + 1 - 2000) or "", "MISMATCH accepted a wrong moment")


def learn(words, data):
    return json.loads(subprocess.run(words, input=data, capture_output=True, check=True).stdout)


class Looks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        built(s.exe, looks.counter)

    def test_count(self):
        """The counter of looks.py and the evidence of check.py agree, also about the change."""
        n, seed = 16, 20031
        data = subprocess.check_output([str(s.exe), "--generate-change", str(n), "4", str(seed), str(BEFORE), str(AFTER)])
        own, pulls = looks.places(n, seed), check.Pulls(n, data)
        cause = lambda d: ("group", d//4) if d < n//2 else ("sticks", d) if d < 3*n//4 else None
        worlds = [{h: cause(h//2) for h in range(2*n)}, {h: cause(own[h//2]) for h in range(2*n)}]
        mates = lambda world, h: [a for a in world if world[a] == world[h]] if world[h] else []
        for labels in (1024, 512):
            seen = lossy = 0
            noticed = {}
            changed = [h for h in range(2*n) if worlds[0][h] and mates(worlds[0], h) != mates(worlds[1], h)]
            for h in range(2*n):
                steps, late = pulls.of(h, 0), 0
                for i in range(0, len(steps) - labels + 1, labels):
                    look = steps[i:i+labels]
                    # The look before took the pulls up to its last one.
                    first = steps[i-1] + 1 if i else 0
                    world = worlds[0] if look[-1] <= BEFORE else worlds[1] if first > BEFORE else None
                    if world and world[h]:
                        seen += 1
                        lossy += not all(pulls.passes(look, mates(world, h)))
                    if h in changed and look[-1] > BEFORE:
                        late += 1
                        if h not in noticed and not all(pulls.passes(look, mates(worlds[0], h))):
                            noticed[h] = late, look[-1] - BEFORE
            got = looks.count(n, own, BEFORE, labels, data)
            self.assertEqual([int(got[k]) for k in ("looks", "with_a_loss", "changed_handles", "noticed", "by_first_look", "by_second_look", "last_noticed_at")],
                             [seen, lossy, len(changed), len(noticed), *(sum(k == look for look, _ in noticed.values()) for k in (1, 2)),
                              max(at for _, at in noticed.values())], f"MISMATCH count of {labels}")
            self.assertGreater(seen, 0)


class Learners(unittest.TestCase):
    """Until the change a learner that goes on is the usual one. A new learner is the usual one
    on the second stretch. A learner sees no change, so whatever does not read the layout is as
    if the whole stream were a usual one."""

    @classmethod
    def setUpClass(cls):
        built(s.exe, second)
        cls.n, cls.seed = 16, 20031
        cls.data = subprocess.check_output([str(s.exe), "--generate-change", "16", "4", str(cls.seed), str(BEFORE), str(AFTER)])
        cls.places = json.loads(subprocess.check_output([str(s.exe), "--places", "16", "4", str(cls.seed)]))
        jobs = {}
        stretches = dict(before=(cls.data[:BEFORE+1], BEFORE), after=(cls.data[BEFORE+1:], AFTER), joined=(cls.data, BEFORE + AFTER + 1))
        for arm, own in s.arms.items():
            more = own.get("words", "").split()
            jobs[arm] = cls.words(own["source"], AFTER, *more, f"change={BEFORE}:{own['start']}"), cls.data
            for name, (data, steps) in stretches.items() if more else ():
                jobs[arm, name] = cls.words(own["source"], steps, *more), data
        for source in s.older:
            for name, (data, steps) in stretches.items():
                jobs[source, name] = cls.words(source, steps), data
        # A usual learner would be handed items by the old layout. A schedule names the hosts.
        at = {p: d for d, p in enumerate(cls.places)}
        old, new = [0, 8, 16, 18, 20, 22], [2*at[p] for p in (0, 4, 8, 9, 10, 11)]
        cls.late = [next(2*at[4*g+i] + side for i in range(4) for side in (0, 1) if 2*at[4*g+i] + side not in old) for g in (0, 1)]
        cls.late += [2*at[p] for p in range(8, 12) if at[p] >= 12]
        for name, hosts in (("after", [(h, 0) for h in sorted(new)]), ("joined", [(h, 0) for h in old] + [(h, BEFORE) for h in cls.late])):
            data, steps = stretches[name]
            words = cls.words("handed", steps, "schedule=" + ",".join(f"{h}@{at}" for h, at in hosts))
            jobs["handed", name] = ["scheduled" if w == "supplied" else w for w in words], data
        with ThreadPoolExecutor(max_workers=4) as pool:
            # The GRU takes longest, so its runs start first.
            order = sorted(jobs, key=lambda name: "gru" not in str(name))
            cls.out = dict(zip(order, pool.map(lambda name: learn(*jobs[name]), order)))
        cls.pulls = dict(kept=check.Pulls(16, cls.data), fresh=check.Pulls(16, cls.data[BEFORE+1:]))

    @classmethod
    def words(cls, source, steps, *more):
        return [str(s.exe), str(cls.n), "4", str(cls.seed), str(steps), *s.settings["commands"][str(cls.n)][source].split(), *more]

    def same(self, a, b, skip, where):
        self.assertEqual({k: v for k, v in a.items() if k not in (*MACHINE, *skip)}, {k: b.get(k) for k in a if k not in (*MACHINE, *skip)},
                         f"MISMATCH {where}")

    def test_before(self):
        for arm, own in s.arms.items():
            before = self.out[arm]["before"]
            if own["start"] == "fresh":
                self.assertIsNone(before)
            else:
                usual = self.out[arm if own.get("words") else own["source"], "before"]
                if own["start"] == "deleted":
                    self.assertEqual((before["removals"], sum(before["silenced_by_host"])), ([], 0), "MISMATCH gone before the change")
                    before = {k: v for k, v in before.items() if k not in ("removals", "silenced_by_host")}
                self.assertEqual(before.keys(), usual.keys())
                self.same(usual, before, (), f"{arm} before the change")

    def unread(self, a, b, where):
        """Everything but what is scored against the layout."""
        layout = ("stream_digest", "T", "fine", "selection", "selection_samples", "blocks", "final", "items", "growth")
        self.same(a, b, layout, where)
        self.assertEqual(a["final"][2:5], b["final"][2:5], f"MISMATCH outcomes of {where}")
        if a["growth"]:
            self.assertGreater(len(a["growth"]["events"]), 0)
            self.assertEqual(a["growth"], b["growth"], f"MISMATCH items of {where}")
            a, b = ([{k: v for k, v in item.items() if k != "true"} for item in r["items"]] for r in (a, b))
            self.assertEqual(a, b, f"MISMATCH what the items of {where} learned")
            self.assertTrue(any("line" in item for item in a))

    def test_fresh(self):
        for source in ("found", "lean", "handed", "trace", "gru"):
            a, b = self.out[source, "after"], self.out[f"{source}-fresh"]
            self.unread(a, b, f"{source} started at the change")
            self.assertEqual([x[:1] + x[2:5] for x in a["blocks"]], [x[:1] + x[2:5] for x in b["blocks"]], f"MISMATCH blocks of {source}")

    def test_kept(self):
        for source in ("found", "handed", "trace", "gru"):
            self.unread(self.out[source, "joined"], self.out[f"{source}-kept"], f"{source} across the change")
        self.unread(self.out["lean", "joined"], self.out["lean-kept"], "lean across the change")
        for arm in ("found-weeded", "lean-weeded"):
            self.unread(self.out[arm, "joined"], self.out[arm], f"{arm} across the change")

    def lawful(self, arm, r):
        own = s.arms[arm]
        weed = own.get("words") == "stale=remove"
        pulls = self.pulls["fresh" if own["start"] == "fresh" else "kept"]
        if own["start"] != "fresh":
            check.weigh(16, own["source"], r["before"], self.data[:BEFORE+1], pulls, weed)
        check.weigh(16, own["source"], r, pulls.data, pulls, weed)
        return check.audit(r, own, self.pulls, BEFORE)

    def test_removals(self):
        """The rules hold on every arm that removes items, and an altered record is refused."""
        for arm in check.removing:
            self.assertGreater(self.lawful(arm, self.out[arm]), 0)
        check.beside_kept({arm: self.out[arm] for arm in s.arms}, BEFORE + 1)
        gone = self.out["found-deleted"]
        self.assertEqual([[at, host, born] for at, host, born, _ in reversed(gone["removals"])],
                         [[BEFORE, v["host"], v["born"]] for v in gone["before"]["items"]], "MISMATCH deleted items")
        self.assertEqual({v["looked"] is None for v in gone["before"]["items"]}, {True, False}, "MISMATCH no item of each kind")
        for arm in ("found-weeded", "lean-weeded"):
            self.assertTrue([v for v in self.out[arm]["removals"] if v[3] is None and v[0] > BEFORE], f"MISMATCH nothing stale in {arm}")
        self.assertTrue([v for v in self.out["lean-kept"]["removals"] if v[3] is not None], "MISMATCH no copy")

        def altered(arm, change, says):
            r = copy.deepcopy(self.out[arm])
            change(r)
            refuses(self, says, self.lawful, arm, r)
        own = lambda r: next(v for v in r["removals"] if v[3] is None and v[0] >= BEFORE)

        def moved(r):
            own(r)[0] += 1

        def missing(r):
            at, host, born, _ = v = own(r)
            r["removals"].remove(v)
            r["items"].insert(0, dict(host=host, born=born, looked=None))

        def spoken(r):
            v = next(v for v in r["removals"] if v[3] is not None)
            v[3] = None
        altered("found-weeded", moved, "")
        altered("found-deleted", moved, "")
        altered("found-weeded", missing, "")
        altered("lean-weeded", spoken, "removal of")
        for field in ("test_fits", "source_updates", "source_auxiliary"):
            altered("found-weeded", lambda r: r.update({field: r[field] + 1}), field)
        r, kept = self.out["lean-kept"], self.out["found-kept"]
        kept = dict(kept, removals=[], before=dict(kept["before"], removals=[]))
        # The same items under a rule that says nothing of copies, and with a rule for stale ones.
        refuses(self, "removal of", check.lawful, r, self.pulls["kept"], False, False)
        refuses(self, "removal of", check.lawful, kept, self.pulls["kept"], False, True)

    def test_removals_of_a_failed_run(self):
        """A run that stops early stands in for one that failed there."""
        for arm, after in (("found-weeded", 60000), ("found-deleted", 100)):
            own = s.arms[arm]
            words = self.words("found", after, *own.get("words", "").split(), f"change={BEFORE}:{own['start']}")
            r = learn(words, self.data[:BEFORE + after + 2])
            r["failed"] = r["head_updates"]
            self.assertGreater(len(r["removals"]), 0, f"MISMATCH nothing went in {arm}")
            check.audit(r, own, self.pulls, BEFORE)
            r["removals"][-1][0] -= 1
            refuses(self, "", check.audit, r, own, self.pulls, BEFORE)
        # One that fails before the change has deleted nothing. Only copies went.
        r = learn(self.words("lean", BEFORE - 1), self.data[:BEFORE])
        r.update(failed=BEFORE - 1, before=copy.deepcopy(r))
        check.audit(r, dict(s.arms["found-deleted"], source="lean"), self.pulls, BEFORE)

    def test_nothing_to_delete(self):
        """Before its first item a learner loses nothing, so deleting must be keeping."""
        data = subprocess.check_output([str(s.exe), "--generate-change", "16", "4", str(self.seed), "9000", "30000"])
        a, b = (learn(self.words("found", 30000, f"change=9000:{how}"), data) for how in ("kept", "deleted"))
        self.assertEqual((a["before"]["items"], b["removals"], len(a["items"]) > 0), ([], [], True))
        columns = t.item_columns(16, b, s.arms["found-deleted"])
        self.assertEqual(columns.keys(), t.item_columns(16, self.out["found-deleted"], s.arms["found-deleted"]).keys(), "MISMATCH columns")
        self.same({k: v for k, v in a.items() if k != "before"}, b, (), "deleting nothing")

    def test_steps(self):
        for source in ("oracle", "trace", "gru"):
            self.assertNotEqual(self.out[f"{source}-steps"]["final"][2:5], self.out[f"{source}-kept"]["final"][2:5], "MISMATCH steps started again")
        """A cell has a clock of its own beside those of the heads. A second loop starts both
        again, or the heads' alone, and only the first may agree."""
        jobs = [(source, what) for source in ("trace", "gru") for what in ("both", "heads")]

        def clocks(job):
            source, what = job
            initial = self.words(source, AFTER)[10]
            return learn([str(second), "16", str(self.seed), str(BEFORE), str(AFTER), source, initial, what], self.data)
        with ThreadPoolExecutor(max_workers=4) as pool:
            ends = dict(zip(jobs, pool.map(clocks, jobs)))
        for source in ("trace", "gru"):
            end = self.out[f"{source}-steps"]["final"][3:5]
            self.assertEqual(ends[source, "both"], end, f"MISMATCH both clocks of {source}")
            self.assertNotEqual(ends[source, "heads"], end, f"MISMATCH the heads' clocks alone in {source}")

    def test_refusals(self):
        found, oracle = (self.words(source, AFTER) for source in ("found", "oracle"))
        for words in ([*found, f"change={BEFORE}:steps"], [*found, f"change={BEFORE}:kept", "after=10"], [*oracle, "change=1:gone"],
                      [*oracle, "change=1:kept", "change=1:kept"], [*oracle, "heads=restart"], [*oracle, "change=0:kept"],
                      [*found, "stale=remove", "after=10"], [*found, "stale=yes"], [*oracle, "stale=remove"],
                      [*self.words("handed", AFTER), "stale=remove"], [*(w for w in found if w[:5] != "heads"), "heads=look", "stale=remove"],
                      [*oracle, f"change={BEFORE}:deleted"], [*self.words("handed", AFTER), f"change={BEFORE}:deleted"],
                      [*(w for w in found if w[:5] != "heads"), "heads=weights", f"change={BEFORE}:deleted"],
                      [*(w if i != 7 else "8" for i, w in enumerate(self.words("handed", AFTER))), f"change={BEFORE}:kept"]):
            self.assertNotEqual(subprocess.run(words, input=self.data, capture_output=True).returncode, 0, f"MISMATCH accepted {words[-1]}")

    def test_look_across(self):
        """An item made before the change whose look comes after it, rebuilt from the stream."""
        crossed = 0
        for v in self.out["found-kept"]["items"]:
            again = check.rebuild(self.data, dict(v, drawers=16), "evidence:0.001:A/8", 1024)
            self.assertEqual({k: v.get(k) for k in again}, again, "MISMATCH item")
            crossed += v["looked"] is not None and v["born"] < BEFORE < v["looked"]
        self.assertGreater(crossed, 0, "MISMATCH no look crosses the change")

    def test_items_at_the_change(self):
        """This change falls on a check of the creation test. An item admitted there is old,
        while the items handed over at the same step are new."""
        self.assertEqual(BEFORE % 1000, 0)
        for source in ("found", "handed"):
            r = copy.deepcopy(self.out[f"{source}-kept"])
            if source == "found":
                for v in r["items"][:1] + r["before"]["items"][:1]:
                    v["born"] = BEFORE
                for run in (r, r["before"]):
                    run["growth"]["events"][0][0] = BEFORE
            ours, theirs = t.item_columns(16, r, s.arms[f"{source}-kept"]), check.items_of(16, r, self.places, check.layout(16, self.places), source, BEFORE)
            self.assertEqual(ours, theirs, f"MISMATCH items of {source}")
            self.assertEqual(ours["items_since"], len(r["items"]) - len(r["before"]["items"]), f"MISMATCH new items of {source}")
        for arm, own in s.arms.items():
            if own["source"] in ("handed", *check.seekers):
                r = self.out[arm]
                ours = t.item_columns(16, r, own)
                theirs = check.items_of(16, r, self.places, check.layout(16, self.places), own["source"],
                                        None if own["start"] == "fresh" else BEFORE, own["start"] == "deleted")
                self.assertEqual(ours, theirs, f"MISMATCH items of {arm}")
                if own.get("words"):
                    self.assertTrue(ours["stale_removed"] and not ours["unchanged_removed"], f"MISMATCH what went in {arm}")

    def test_truth(self):
        places = self.places
        errors, _ = check.filtered(16, places, self.data, BEFORE + 1)
        sums = [0., *itertools.accumulate(errors)]
        for arm in s.arms:
            check.constant_errors(self.out[arm], sums, BEFORE + 1)
            if self.out[arm]["before"]:
                check.constant_errors(self.out[arm]["before"], sums, 0)
        refuses(self, "the constant answer's error", check.constant_errors, self.out["oracle-kept"], sums, BEFORE)


class Tables(unittest.TestCase):
    """Made-up runs, since a table must not depend on what a learner does."""

    def test_relapse(self):
        pin = t.pins[16]
        run = dict(failed=None, T=None, fine=4000, blocks=[[at, e] for at, e in zip((1000, 1189, 1414, 1682, 2000, 4000), (0, 0, 0, 0, pin, 0))])
        run["T"] = 4000
        self.assertEqual(check.arrival(run, pin), (4000, 4000), "MISMATCH relapse")
        refuses(self, "arrival", check.arrival, dict(run, fine=2000), pin)
        refuses(self, "arrival of a failed run", check.arrival, dict(run, failed=3), pin)

    def test_summaries(self):
        """Both scripts sum up the same rows alike, with a miss, a failure and a gate."""
        def row(seed, before, fine, failed=None, **k):
            own = dict(drawers=16, seed=seed, arm="gru-kept", mates=1., failed_at=failed, before_T=before, before_fine=before, T=fine, fine=fine)
            return own if failed else dict(own, before_D=.1*seed, D=.2*seed, below=1, **{c: seed*.01 for c in t.classes})
        for rows in ([row(1, 5, 6), row(2, None, 7), row(3, 4, None)], [row(1, 5, 6), row(2, 4, None, failed=9)],
                     [row(1, 5, 6), row(2, 4, None, failed=9), row(3, None, None), row(4, None, None)]):
            out = t.summarise(rows)
            again = check.total_row("gru-kept", s.arms["gru-kept"], [{k: v for k, v in r.items() if k not in ("drawers", "seed", "arm")} for r in rows])
            check.compare({k: "" if v is None else str(v) for k, v in out.items()}, again, "rows")
            self.assertEqual((out["before_fine_arrivals"], out["fine_arrivals"], out["before_and_after"]),
                             (2, 2, 1) if len(rows) == 3 else (2, 1, 1), "MISMATCH counts")
            self.assertEqual(out.get("missed_coin_new"), {3: .03, 2: None, 4: .035}[len(rows)], "MISMATCH error of the misses")

    def test_pairs(self):
        a, b = [4, None, 8, 8, None], [2, 3, 8, None, None]
        rows = [dict(seed=i, arm=arm, T=v, fine=v) for arm, own in (("gru-kept", a), ("gru-fresh", b), ("gru-steps", b)) for i, v in enumerate(own)]
        found = [r for r in t.pair_rows(16, rows) if r["arm"] == "gru-kept"]
        self.assertEqual([(r["later"], r["tied"], r["earlier"], r["joint"]) for r in found], [(2, 2, 1, 2)]*2, "MISMATCH pairs")
        self.assertEqual(t.others("gru-steps"), ["gru-fresh"], "MISMATCH arms beside")
        self.assertEqual(t.others("gru-fresh"), [], "MISMATCH arms beside")
        check.compare({k: str(v) for k, v in found[0].items()}, check.pair(a, b), "pairs")
        refuses(self, "streams of two arms", t.beside, {1: 1}, {2: 1})

    def test_groups(self):
        """At 16 drawers there are two new groups. Drawers 2 and 6 change places here, so drawer 6 is
        in the first new group and drawer 2 in the second."""
        places = [0, 1, 6, 3, 4, 5, 2, *range(7, 16)]

        def run(*since, before=()):
            events = [[at, host, 0, .2, None] for at, host in before]
            own = dict(head_updates=1000, growth=dict(events=events))
            return dict(places=places, before=own, growth=dict(events=[*events, *([1000 + at, host, 0, .2, None] for at, host in since)]))
        # Handle 12 belongs to drawer 6 and handle 4 to drawer 2. Handle 16 sticks and is no group.
        self.assertEqual(groups.last(16, run((5, 0), (7, 12), (9, 4), (11, 8), (13, 16))), 9, "MISMATCH the first items of the new groups")
        self.assertEqual(groups.last(16, run((5, 12), before=[(300, 4), (400, 8)])), float("inf"), "MISMATCH an item from before the change")
        self.assertEqual(groups.last(16, dict(run((5, 0), (9, 4)), before=None)), 1009, "MISMATCH a new learner's steps")
        never = float("inf")
        self.assertEqual(groups.summarise([4, never, 2, 9]), dict(streams=4, left_out=1, last_median=6.5), "MISMATCH a group that was left out")
        self.assertEqual(groups.summarise([4, never, never, 9])["last_median"], None, "MISMATCH a median that no stream has")

    def test_groups_file(self):
        """groups.csv is what its script makes of the records, and nothing else is written."""
        written = {}
        with mock.patch.object(t, "write", lambda name, rows: written.update({name: [{k: "" if v is None else str(v) for k, v in r.items()} for r in rows]})):
            groups.main()
        with open(s.root / "groups.csv", newline="") as f:
            self.assertEqual(written, {"groups.csv": list(csv.DictReader(f))}, "MISMATCH groups.csv")

    def test_altered_records(self):
        """A record that says something else is refused before it reaches a table."""
        command, result = s.command(16, 1, "found-kept"), dict(final=1, places=[0])
        f = s.fresh
        record = dict(program="p", command=command, sha256="s", inputs=f.digest(["p", command, "s"]), checksum=f.checksum(result), result=result)
        self.assertTrue(f.matches(record, "p", command, "s"))
        for change in (dict(command=[*command[:-1], "change=1:kept"]), dict(sha256="t"), dict(result=dict(result, final=2)),
                       dict(result=dict(result, places=[1])), dict(program="q")):
            self.assertFalse(f.matches({**copy.deepcopy(record), **change}, "p", command, "s"), f"MISMATCH accepted {list(change)}")
        for column, value in (("D", "0.2"), ("later", "3"), ("fine", "")):
            row = dict(D="0.1", later="2", fine="7")
            refuses(self, "", check.compare, dict(row, **{column: value}), dict(D=.1, later=2, fine=7), "row")

    def test_settings(self):
        s.check_commands()
        for n in s.sizes:
            for phase in ("trial", "series"):
                self.assertEqual({arm: s.command(n, 1, arm)[5:] for m, _, arm in s.jobs(phase) if m == n},
                                 check.expected(n, s.settings, phase), "MISMATCH commands")
        self.assertEqual([sum(m == n for m, *_ in s.jobs("series")) for n in s.sizes], [18*30, 9*30], "MISMATCH number of runs")
        for arm, change in (("found-weeded", dict(words="")), ("found-deleted", dict(start="kept")), ("lean-kept", dict(sizes=[16, 64])),
                            ("gru-kept", dict(words="stale=remove")), ("oracle-kept", dict(start="deleted"))):
            arms = {**s.arms, arm: {**s.arms[arm], **change}}
            refuses(self, "arm", check.expected, 16, dict(s.settings, arms=arms), "series")

    def test_borrowed(self):
        """The 90 records of runs/e2-lean count only while tables.py and settings.json here stay as they
        were when it ran. Its own check refuses an edit too, but nobody who edits them would run that."""
        lean = runpy.run_path("runs/e2-lean/check.py")
        records = [*Path("runs/e2-lean/series").glob("*/*.json")]
        self.assertGreaterEqual(len(records), 90, "MISMATCH the records of runs/e2-lean")
        lean["frozen"]({json.loads(path.read_text())["commit"] for path in records})


if __name__ == "__main__":
    unittest.main()
