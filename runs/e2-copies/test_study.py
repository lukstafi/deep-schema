"""Exact fixtures only. Learners run on one short stream to compare one account of a run with
another, never to judge an error. Nothing is written."""
import copy
import csv
import io
import itertools
import subprocess
import unittest
from unittest.mock import patch

import check
import study as s
import tables as t

STEPS, GROUP, LOOK = 100000, "evidence:0.001:A/8", 512


def refuses(test, says, f, *args):
    with test.assertRaisesRegex(ValueError, "MISMATCH " + says, msg=f"MISMATCH accepted {says}"):
        f(*args)


def told(arm, whole, Ts, wrong=0, n=16, fine=None):
    """Rows of streams, the first of them with every cause covered."""
    return [dict(drawers=n, seed=i, arm=arm, failed_at=None, T=T, fine=T if fine is None else fine, D=.1, below=0, wrongly_removed=wrong*(i == 0),
                 all_looked_at=1 if i < whole else None) for i, T in enumerate(Ts)]


class Rule(unittest.TestCase):
    def met(self, whole, Ts, handed=(128,)*10):
        rows = [*told("supplied", 10, handed), *told("first-half", whole, Ts)]
        table = [t.summarise([dict(r, drawers=n) for r in rows if r["arm"] == arm]) for n in s.sizes for arm in ("supplied", "first-half")]
        out = t.judge(table)
        again = check.judge({arm: [r for r in rows if r["arm"] == arm] for arm in ("supplied", "first-half")})
        self.assertEqual([out["16"], out["64"]], [again]*2, "MISMATCH two judgements")
        return [again["arms"]["first-half"][k] for k in ("covered", "arrived", "met")]

    def test_edges(self):
        miss = [None]
        for whole, Ts, says in ((6, [256]*6 + miss*4, [True, True, True]), (5, [256]*10, [False, True, False]),
                                (10, [256]*5 + miss*5, [True, False, False]), (10, [257]*10, [True, False, False]),
                                # An even count averages the two middle times.
                                (10, [128]*5 + [384]*5, [True, True, True]), (10, [128]*5 + [385]*5, [True, False, False]),
                                (10, miss*10, [True, False, False]), (0, miss*10, [False, False, False])):
            self.assertEqual(self.met(whole, Ts), says, f"MISMATCH test on {whole} {Ts}")
        self.assertEqual(self.met(10, [1]*10, miss*10), [True, False, False], "MISMATCH no handed time")

    def test_seeds(self):
        rows = told("supplied", 9, [1]*9)
        refuses(self, "number of seeds", check.judge, dict(supplied=rows))
        refuses(self, "number of seeds", t.judge, [dict(t.summarise(rows), drawers=n) for n in s.sizes])

    def test_failed(self):
        rows = told("first-half", 10, [128]*10)
        rows[9] = dict(drawers=16, seed=9, arm="first-half", failed_at=7, T=None, fine=None)
        out = t.judge([dict(t.summarise(own), drawers=n) for n in s.sizes for own in (told("supplied", 10, [128]*10), rows)])
        again = check.judge({"supplied": told("supplied", 10, [128]*10), "first-half": rows})
        self.assertEqual(out["16"], again, "MISMATCH failed run")
        self.assertEqual([again["arms"]["first-half"][k] for k in ("met", "streams_covered", "arrivals")], [True, 9, 9],
                         "MISMATCH a failed run counts as one miss")

    def test_wrong_and_failed(self):
        """A stream that failed is no whole one, and its wrong removals still count."""
        rows = [r for rule in check.rules for n in s.sizes for r in told(f"{rule}-half", 3, [1]*3, 0, n)]
        rows[0] = dict(drawers=16, seed=0, arm="first-half", failed_at=9, T=None, fine=None, wrongly_removed=1)
        rows[6] = dict(rows[0], arm="both-half", wrongly_removed=0)
        by = {(n, f"{rule}-half"): [r for r in rows if (r["drawers"], r["arm"]) == (n, f"{rule}-half")] for n in s.sizes for rule in check.rules}
        out = t.choose(rows, .95)
        self.assertEqual((out, out["winner"], out["line"]), (check.choose(by), "both", "wrong"), "MISMATCH choice with a failed run")

    def test_choice(self):
        """Each line decides only where those before it tie."""
        def chosen(first, both):
            rows = [r for rule, (whole, wrong, times) in (("first", first), ("both", both))
                    for n, T in zip(s.sizes, times) for r in told(f"{rule}-half", whole, [T]*3, wrong, n)]
            out = t.choose(rows, s.settings["choice"]["faster"])
            by = {(n, f"{rule}-half"): [r for r in rows if (r["drawers"], r["arm"]) == (n, f"{rule}-half")] for n in s.sizes for rule in check.rules}
            self.assertEqual(out, check.choose(by), "MISMATCH two choices")
            return out["winner"], out["line"]
        for first, both, says in (((3, 1, (100, 100)), (2, 0, (1, 1)), ("first", "whole")), ((2, 0, (1, 1)), (3, 1, (9, 9)), ("both", "whole")),
                                  ((3, 1, (1, 1)), (3, 0, (9, 9)), ("both", "wrong")), ((3, 0, (9, 9)), (3, 1, (1, 1)), ("first", "wrong")),
                                  ((3, 0, (94, 100)), (3, 0, (100, 100)), ("both", "time")), ((3, 0, (90, 100)), (3, 0, (100, 100)), ("first", "time")),
                                  ((3, 0, (100, 100)), (3, 0, (100, 100)), ("both", "time"))):
            self.assertEqual(chosen(first, both), says, "MISMATCH choice")
        for a, b in itertools.product(((0, 0), (0, 1), (3, 0), (3, 1)), repeat=2):
            chosen((*a, (100, 100)), (*b, (100, 100)))


class Plan(unittest.TestCase):
    def test_seeds(self):
        self.assertEqual(s.seeds("series"), list(range(20231, 20241)), "MISMATCH series")
        for change in (dict(series=[20231, 20241]), dict(series=[20230, 20239]), dict(trial=[20031, 20032, 20231])):
            with patch.dict(s.settings, change):
                refuses(self, "seeds", s.seeds, "series")

    def test_jobs(self):
        with patch.object(s, "ran", lambda phase: (*s.old, "first-half", "first-wide")):
            own = s.jobs("series")
        self.assertEqual((len(own), len(set(own)), own[0][0]), (100, 100, 64), "MISMATCH number of runs")
        self.assertEqual(len(s.jobs("trial")), 42, "MISMATCH number of trial runs")

    def test_commands(self):
        for n, (rule, word), limit in itertools.product(s.sizes, s.settings["added"].items(), s.limits):
            own, base = (s.fresh.command(n, 1, f"{name}-{limit}") for name in (rule, "found"))
            self.assertEqual(own, [*base, word], "MISMATCH more than one word added")


class Learners(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = subprocess.check_output([str(s.fresh.exe), "--generate", "16", "4", "20031", str(STEPS)])
        cls.runs = {arm: cls.learn(arm) for arm in s.arms}

    @classmethod
    def learn(cls, arm):
        command = [w.replace("look=1024", f"look={LOOK}") for w in s.fresh.command(16, 20031, arm, STEPS)]
        return s.fresh.learn(command, cls.data)

    def lawful(self, arm, r):
        return check.lawful(arm.split("-")[0], 16, r, self.data, GROUP, LOOK)

    def test_fixture(self):
        """The two rules part here, and each of them removes something."""
        gone = {arm: self.runs[arm]["removals"] for arm in check.new}
        self.assertTrue(all(gone.values()), "MISMATCH fixture removes nothing")
        self.assertNotEqual(gone["first-half"], gone["both-half"], "MISMATCH the rules agree")

    def test_lawful(self):
        for arm in check.new:
            r = self.runs[arm]
            self.assertEqual(self.lawful(arm, r), len(r["growth"]["events"]), "MISMATCH lives")
            at, host, born, by = r["removals"][0]
            for change in ([at + 1, host, born, by], [at, host, born + 1, by], [at, host, born, host]):
                refuses(self, "", self.lawful, arm, dict(r, removals=[change, *r["removals"][1:]]))
            refuses(self, "", self.lawful, arm, dict(r, removals=r["removals"][1:]))
            other = ("both" if arm.startswith("first") else "first") + arm[-5:]
            refuses(self, "removal", self.lawful, other, r)

    def test_nothing_removed(self):
        """Today's learner keeps items that either rule would have removed."""
        for rule in check.rules:
            refuses(self, "removal of", self.lawful, f"{rule}-half", dict(self.runs["found-half"], removals=[]))

    def test_looks(self):
        """A look that the stream does not give is refused in every arm."""
        for arm in s.arms:
            r = self.runs[arm]
            self.lawful(arm, r)
            for k, v in (("looked", 7), ("watched", 7), ("trained", 7), ("selected", [7])):
                refuses(self, "look of an item", self.lawful, arm, dict(r, items=[dict(r["items"][0], **{k: v}), *r["items"][1:]]))

    def test_nothing_found(self):
        r = dict(self.runs["first-half"], items=[], removals=[], silenced_by_host=[0]*32)
        r["growth"] = dict(r["growth"], events=[])
        self.assertEqual(check.life_counts(16, r)["most_alive"], 0, "MISMATCH occupancy of nothing")
        with patch.object(t, "row_of", lambda *_: {}):
            row = t.seed_row(16, 1, "first-half", r, [], [dict(part=0)])
        self.assertEqual((row["most_alive"], row["made"], row["all_looked_at"]), (0, 0, None), "MISMATCH nothing found")

    def test_coins(self):
        """Two items on one coin are no copies, and a failed run keeps its removals."""
        r = dict(self.runs["first-half"], failed=9, items=[dict(host=25, born=1, looked=5)], removals=[[5, 24, 1, 25]])
        r["growth"] = dict(r["growth"], events=[[1, 24, 0, 1, None], [1, 25, 1, 1, None]])
        mine, = check.removed(16, r).values()
        row, = t.removal_rows(16, 1, "first-half", r)
        self.assertEqual({k: row[k] for k in mine}, mine, "MISMATCH a coin's items")
        self.assertEqual((row["copy"], t.seed_row(16, 1, "first-half", r, [], [])["wrongly_removed"]), (0, 1), "MISMATCH a coin has no copies")
        early = dict(r, failed=None, blocks=[], T=None, fine=None)
        # Beside the coin's two, one cause gets two items and another one.
        early["growth"] = dict(r["growth"], events=[*r["growth"]["events"], [6, 0, 1, 1, None], [6, 1, 2, 1, None], [6, 16, 3, 1, None]])
        early["items"] = [*r["items"], *(dict(host=host, born=6, looked=None) for host in (0, 1, 16))]
        with patch.object(t, "row_of", lambda *_: {}):
            row = t.seed_row(16, 1, "first-half", early, [], [dict(part=p) for p in range(6)])
        for own in (row, check.life_counts(16, early)):
            self.assertEqual((own["made"], own["copies_made"], own["wrongly_removed"]), (5, 1, 1), "MISMATCH copies made beside a coin")
        both = [f["first_look"] for f in (t.time_row(16, 1, "first-half", early, dict(T=1)), check.timed(16, early, dict(T=1)))]
        self.assertEqual(both, [5, 5], "MISMATCH first look of a coin's item")

    def test_scored_looks(self):
        """A block follows every look, also that of an item which goes at once."""
        r = self.runs["both-half"]
        after = {b[0] for b in r["after"]}
        looks = [at for at, *_ in r["removals"] if at + 10000 <= STEPS]
        self.assertTrue(looks and set(looks) <= after, "MISMATCH no block after a look")

    def test_same_start(self):
        for arm in check.new:
            today = self.runs[f"found-{arm.split('-')[1]}"]
            check.same_start(today, self.runs[arm])
            changed = copy.deepcopy(self.runs[arm])
            changed["blocks"][0][1] += 1e-9
            refuses(self, "before the first look", check.same_start, today, changed)

    def test_counts(self):
        """Counts of the learner that differ from what the lives of its items give."""
        for arm in check.new:
            r, cap = self.runs[arm], check.fresh.limits[arm](16)
            g = r["growth"]
            for k, v in (("full_checks", g["full_checks"] + 1), ("first_full", 999), ("asked", g["asked"] + 1), ("refusing_checks", g["refused"] + 1)):
                refuses(self, "", check.grown, 16, dict(r, growth={**g, k: v}), cap)
            refuses(self, "limit", check.grown, 16, r, max(v["beside"] for v in check.lives(r)) - 1)
            for k in check.weighed(16, arm, r, self.data):
                refuses(self, k, check.weighed, 16, arm, {**r, k: r[k] + 1}, self.data)

    def test_times(self):
        """The last cause may lack a look, an item or both, and its first item may have gone."""
        def run(events, items, removals=(), T=256, fine=181):
            return dict(failed=None, head_updates=65536*16, growth=dict(events=[[at, host, i, 1, None] for i, (at, host) in enumerate(events)]),
                        items=[dict(host=h, born=b, looked=at) for h, b, at in items], removals=[list(v) for v in removals],
                        blocks=[[128, .5], [256, .25]], T=T, fine=fine)
        whole, looked = [0, 8, 16, 18, 20, 22], [(h, 1, 40 + h) for h in (0, 8, 16, 18, 20)]
        first, handed = [(1, h) for h in whole], dict(T=128)
        for r, says in ((run(first, [*looked, (22, 1, 70)]), (5, 1, 1, 70, 111)),
                        # The first item of cause 5 went, and the other handle's stayed.
                        (run([*first, (1, 23)], [*looked, (23, 1, 70)], [(70, 22, 1, 23)]), (5, 1, 1, 70, 111)),
                        (run([*first[:5], (3, 22), (9, 23)], [*looked, (23, 9, 90)], [(90, 22, 3, 23)]), (5, 3, 9, 90, 91)),
                        (run(first, [*looked, (22, 1, None)]), (5, 1, None, None, None)),
                        # A look at the very last pull is still a look.
                        (run([*first[:4], (1, 20), (9, 22)], [*looked[:4], (20, 1, None), (22, 9, 65536*16)]), (4, 1, None, None, None)),
                        (run(first[:4], looked[:4]), (4, None, None, None, None))):
            row = t.time_row(16, 1, "first-half", r, handed)
            self.assertEqual({k: row[k] for k in ("last_cause", "first_item", "item", "looked", "look_to_fine")},
                             dict(zip(("last_cause", "first_item", "item", "looked", "look_to_fine"), says)), "MISMATCH times")
            self.assertEqual((row["limit"], row["error_at_limit"]), (256, .25), "MISMATCH limit")
            again = check.timed(16, r, handed)
            self.assertEqual({k: row[k] for k in again}, again, "MISMATCH two accounts of the times")
        self.assertIsNone(t.time_row(16, 1, "first-half", r, dict(T=None))["error_at_limit"], "MISMATCH no handed time")

    def test_columns(self):
        """The study's rows are the check's rows, and a change in any column is refused."""
        reads, listed = {}, {}
        for arm, r in self.runs.items():
            reads[arm] = {**check.fresh.read(16, arm, r, t.fresh.pins[16], self.data),
                          **check.life_counts(16, r)}
            if arm in check.new:
                reads[arm]["asked"] = r["growth"]["asked"]
            listed[arm] = (*check.fresh.listed(16, r), check.removed(16, r))
        runs = {(16, 20031, arm): r for arm, r in self.runs.items()}
        made = t.fresh.build(runs)
        made["removals"] = [row for arm, r in self.runs.items() for row in t.removal_rows(16, 20031, arm, r)]
        made["times"] = [t.time_row(16, 20031, arm, r, self.runs["supplied"]) for arm, r in self.runs.items()]
        own = dict(times=lambda row: check.timed(16, self.runs[row["arm"]], self.runs["supplied"]), seeds=lambda row: reads[row["arm"]], table=lambda row: check.total([reads[row["arm"]]]),
                   items=lambda row: listed[row["arm"]][0][int(row["host"])], causes=lambda row: listed[row["arm"]][1][int(row["part"])],
                   removals=lambda row: listed[row["arm"]][2][int(row["host"]), int(row["admitted"])],
                   ratios=lambda row: check.fresh.beside([reads[row["arm"]]], [reads[row["against"]]], row["grid"]))
        self.assertEqual(len(made["removals"]), sum(len(v[2]) for v in listed.values()), "MISMATCH number of removals")
        for name, rows in made.items():
            f = io.StringIO()
            writer = csv.DictWriter(f, dict.fromkeys(k for row in rows for k in row))
            writer.writeheader()
            writer.writerows(rows)
            f.seek(0)
            for row in csv.DictReader(f):
                mine = own[name](row)
                if name == "removals":
                    row.pop("admitted")
                check.compare(row, mine, name)
                for k in row:
                    if k in mine or k not in check.fresh.names:
                        refuses(self, "", check.compare, {**row, k: "9e9"}, mine, f"{k} in {name}")


if __name__ == "__main__":
    unittest.main()
