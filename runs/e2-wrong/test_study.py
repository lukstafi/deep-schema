"""Exact fixtures only. Made-up records at 16 drawers, where handles 0 to 7 and 8 to 15 share a
convention and 16 to 23 stick in pairs. No learner runs and nothing is written. Tables
reads the committed records, with one of them taken out or cut."""
import copy
import unittest
from unittest import mock

import check
import study as s
import tables as t

RIGHT = [(1, 20, 50, range(8)), (13, 20, 52, range(8, 16)), (16, 40, 70, (16, 17)), (19, 40, 71, (18, 19)), (22, 60, 90, (22, 23)), (20, 80, 110, (20, 21))]


def record(own, removals=(), error=0.1, wrong=None):
    """Items as handle, admission, look and choice, with one look at most a step."""
    items = [dict(host=h, born=b, looked=at, true=[a for a in range(32) if check.cause(16, a) == check.cause(16, h)], selected=sorted(chosen)) for h, b, at, chosen in own]
    parts = [error]*10 if wrong is None else [error]*(len(wrong) + 1)
    blocks = [[at, error, parts] for at in (1000, 2000, 4000)]
    events = sorted([[b, h, 0, 0.5, None] for h, b, *_ in own] + [[b, h, 0, 0.5, None] for _, h, b, _ in removals])
    out = dict(items=items, removals=[list(r) for r in removals], silenced_by_host=[0]*32, growth=dict(events=events),
               blocks=blocks, final=[6000, error, parts], T=2000, fine=2000)
    return out if wrong is None else dict(out, wrong=wrong)


def case(host, born, looked, *pulls):
    return [dict(host=host, born=born, looked=looked, pull=p) for p in pulls]


def erring(pull, host=1):
    return [(h, b, at, [*chosen, *([pull] if h == host else [])]) for h, b, at, chosen in RIGHT]


class Row(unittest.TestCase):
    def rows(self, r, own, arm="kept", plain=None):
        """The row by both scripts, which must agree."""
        plain = plain or record(RIGHT)
        groups = {(m["host"], m["pull"]): m for m in s.possible(16, plain)}
        m = groups[own[0]["host"], own[0]["pull"]] if len(own) == 1 else None
        r["wrong"] = [[v["host"], v["born"], v["pull"], v["looked"]] for v in own]
        one = t.case_row(16, 20031, arm, own, r, plain, m)
        two = check.expected(16, 20031, "development", arm, r, plain, {k: s.group(v) for k, v in groups.items()})
        self.assertEqual({k: v for k, v in one.items() if v is not None}, {k: v for k, v in two.items() if v is not None}, "MISMATCH the two scripts")
        return one

    def test_another_handle(self):
        own = [v if v[0] != 20 else (21, 85, 130, (20, 21)) for v in erring(20)]
        row = self.rows(record(own, error=0.2, wrong=[0]), case(1, 20, 50, 20))
        self.assertEqual((row["lost"], row["wait"], row["by"], row["case"], row["others_lost"]), (False, 20, "another", "sticking serving free", 0), "MISMATCH another handle")
        self.assertAlmostEqual(row["mean_ratio"], 2, msg="MISMATCH the mean over the stream")

    def test_a_watching_item_is_no_cover(self):
        own = [v if v[0] != 20 else (21, 85, None, ()) for v in erring(20)]
        row = self.rows(record(own, wrong=[0]), case(1, 20, 50, 20))
        self.assertEqual((row["lost"], row["wait"], row["by"]), (True, None, None), "MISMATCH a cause whose item still watches")

    def test_watched(self):
        plain = record(RIGHT, removals=[(71, 23, 60, 19)])
        self.assertEqual({m["pull"] for m in s.possible(16, plain) if m["host"] == 19 and m["watched"]}, {22}, "MISMATCH an item that went at this look")
        self.assertEqual({m["pull"] for m in s.possible(16, plain) if m["host"] == 16 and m["watched"]}, {19, 22, 23}, "MISMATCH an item that watches")
        row = self.rows(record([v if v[0] != 13 else (15, 20, 53, range(8, 16)) for v in erring(13)], removals=[(50, 13, 20, 1)], wrong=[0]), case(1, 20, 50, 13))
        self.assertEqual((row["removed_there"], row["case"], row["wait"]), (1, "convention serving watched", 1), "MISMATCH a watching item that goes at once")

    def test_repair(self):
        own = [v for v in RIGHT if v[0] != 1] + [(3, 120, 150, range(8))]
        row = self.rows(record(own, removals=[(82, 1, 20, None)], wrong=[0]), case(1, 20, 50, 20), arm="weeded")
        self.assertEqual((row["went"], row["went_after"], row["gap"], row["by"], row["wait"]), (1, 32, 68, "named", 0), "MISMATCH an item that finds its mistake")
        row = self.rows(record(own[:-1], removals=[(82, 1, 20, None)], wrong=[0]), case(1, 20, 50, 20), arm="weeded")
        self.assertEqual((row["gap"], row["others_lost"], row["lost"]), (None, 1, False), "MISMATCH a cause that its item left for good")

    def test_a_second_gap(self):
        """The cause gets an item that looks at 150 and goes at 182, and then one that looks at 250."""
        own = [v for v in RIGHT if v[0] != 1] + [(3, 200, 250, range(8))]
        r = record(own, removals=[(82, 1, 20, None), (182, 4, 120, None)], wrong=[0])
        both = [t.without([(50, 1, 20, 82), (150, 4, 120, 182), (250, 3, 200, t.inf)], 82, 2**20)]
        plain = record(RIGHT)
        r["wrong"] = [[1, 20, 20, 50]]
        row = check.expected(16, 20031, "development", "weeded", r, plain, {(1, 20): "sticking serving free"}, lambda host, born: 150)
        self.assertEqual((both + [row["gap"]], row["went"], row["others_went"]), ([136, 136], 1, 1), "MISMATCH the time a cause has no item")

    def test_two(self):
        own = [v for v in erring(20) if v[0] != 20]
        row = self.rows(record(own, wrong=[0, 0]), [*case(1, 20, 50, 20), *case(13, 20, 52, 21)])
        self.assertEqual((row["lost"], row["case"], row["at"]), (True, "two", 52), "MISMATCH a drawer without a handle left")


class Pulls:
    """A handle pulled at every step. Each entry of fails is a pull and the look, from 0, that it does not pass."""

    def __init__(self, *fails):
        self.fails = fails

    def of(self, host, start, end=t.inf):
        return list(range(start + 1, 5000))

    def looks(self, host, born):
        return 1024, [1, 2], None

    def passes(self, at, pulls):
        return [(p, (at[0] - 1025) // 1024) not in self.fails for p in pulls]


class FoundOut(unittest.TestCase):
    def test_next_look_by_the_planted_pull(self):
        wrong = [0, 0, 9, 1024]
        self.assertTrue(check.found_out(Pulls((9, 0)), wrong, 2048), "MISMATCH an item that goes by its mistake at its next look")
        for what, pulls, gone in (("a later look", Pulls((9, 1)), 3072), ("another pull", Pulls((1, 0)), 2048), ("both pulls", Pulls((9, 0), (1, 0)), 2048),
                                  ("a removal at another step", Pulls((9, 0)), 3072), ("no removal", Pulls((9, 0)), None)):
            self.assertFalse(check.found_out(pulls, wrong, gone), f"MISMATCH {what}")


class Tables(unittest.TestCase):
    def test_an_incomplete_series_writes_nothing(self):
        """A run that is missing or lacks one scalar stops the tables before the first is written."""
        load, broken = t.fresh.load, s.root / "64-20033" / "weeded-plain.json"
        for what, change in (("a missing run", lambda r: None),
                             ("a run without its peak heap", lambda r: dict(r, result={k: v for k, v in r["result"].items() if k != "peak_heap_bytes"}))):
            with (self.subTest(what), mock.patch.object(t, "write") as write, mock.patch.object(t.fresh, "matches", lambda record, *_: record is not None),
                  mock.patch.object(t, "look", lambda n, seed, host, born: born),
                  mock.patch.object(t.fresh, "load", lambda path: change(load(path)) if path == broken else load(path))):
                with self.assertRaisesRegex(ValueError, "MISMATCH .*64-20033/weeded-plain"):
                    t.main()
                write.assert_not_called()


class Draw(unittest.TestCase):
    def test_both_scripts(self):
        plain = record(RIGHT)
        plain["growth"]["events"] = [[b, h, i, 0.5, None] for i, (h, b, *_) in enumerate(RIGHT)]
        for seed, count in ((20031, 37), (20032, 37), (20033, 37), (20231, 15)):
            both = s.two(16, seed, plain)
            own = {((m["host"], m["pull"]),) for m in s.cases(16, seed, plain)} | ({tuple((m["host"], m["pull"]) for m in both)} if both else set())
            self.assertEqual((own, len(own)), (check.drawn(16, seed, s.sets[seed], plain)[1], count), "MISMATCH cases")

    def test_wrong_plain(self):
        for change in (lambda v: v["items"].pop(), lambda v: v["items"][0]["selected"].append(20)):
            plain = copy.deepcopy(record(RIGHT))
            change(plain)
            with self.assertRaises(ValueError, msg="MISMATCH a run without a mistake that has one"):
                s.possible(16, plain)


class Summary(unittest.TestCase):
    def test_a_miss_is_later_than_any_wait(self):
        self.assertEqual(t.spread("wait", [5, None, 7]), dict(wait_least=5, wait_median=7, wait_most=None), "MISMATCH a miss in the median")


if __name__ == "__main__":
    unittest.main()
