"""Hand checks of runs/e2-look. No learner runs and nothing under runs/ is written."""
from array import array
import copy
import io
import random
import unittest
from unittest.mock import Mock, patch

import check
import look
import replay
import tables


def refuses(test, says, f, *args):
    with test.assertRaisesRegex(ValueError, "MISMATCH " + says, msg=f"MISMATCH accepted {says}"):
        f(*args)


def made_up(n, steps, seed):
    """Pulls and outcomes drawn at random. An item learns something from them whatever they mean."""
    rng = random.Random(seed)
    return array("B", (2*rng.randrange(2*n) + (rng.random() < .6) for _ in range(steps + 1)))


def block(at, d, n=16):
    return [at, d, 0, 0, 0, 0, [d]*(n//8 + n//4) + [0.]*(n//4), []]


class Item(unittest.TestCase):
    def test_after(self):
        for a, b in ((.02, .97), (.05, .97), (-.01, .9), (.3, -.2), (0., 1.), (.1, 1.2)):
            for k in (0, 1, 7, 400):
                v = .3
                for _ in range(k):
                    v = min(1, max(0, a + b*v))
                self.assertAlmostEqual(replay.after(.3, k, a, b), v, 12, f"MISMATCH {k} steps of {a} + {b}v")

    def test_belief(self):
        def exact(n, host, action, obs, k):
            size, rate, base = replay.belief(n, host, action, obs)
            return base + size*rate**k
        # A drawer that was just pulled opens again with probability 1/N, then 1 - (1 - 1/N)^2.
        self.assertAlmostEqual(exact(16, 16, 17, 0, 1), 1/16, msg="MISMATCH sticking")
        self.assertAlmostEqual(exact(16, 16, 17, 1, 2), 1 - (15/16)**2, msg="MISMATCH sticking")
        # Drawers 0 and 1 have different marks, so left on one goes with right on the other.
        self.assertAlmostEqual(exact(16, 0, 3, 1, 1), .99, msg="MISMATCH convention")
        self.assertAlmostEqual(exact(16, 0, 2, 1, 1), .01, msg="MISMATCH convention")
        self.assertAlmostEqual(exact(16, 0, 0, 0, 1), .01, msg="MISMATCH convention")

    def test_parts(self):
        for n in (16, 64, 256):
            for host in range(2*n):
                self.assertEqual(replay.part(n, host)[0], check.cause(n, host), "MISMATCH cause")

    def test_two_ways(self):
        """From label to label and pull by pull give the same item, whatever its look chose."""
        n, steps = 16, 40000
        stream = made_up(n, steps, 1)
        where = replay.places(n, stream)
        for host, chosen in ((16, [16, 17]), (0, list(range(8))), (18, [18]), (4, [1, 4, 30])):
            v = dict(host=host, looked=1500, selected=chosen)
            again = replay.item(n, stream, where, v, [(steps//2 - 512*n + 1, steps//2 + 1), (steps - 512*n + 1, steps + 1)], [2000, 12000])
            windows, had = check.plainly(n, stream, dict(v, line=again["line"]), [steps//2, steps])
            self.assertEqual(again["had"], had, "MISMATCH labels")
            for a, b in zip(again["windows"], windows, strict=True):
                for x, y in zip(a, b, strict=True):
                    self.assertEqual(x[0], y[0], "MISMATCH steps")
                    for p, q in zip(x[1:], y[1:]):
                        self.assertAlmostEqual(p, q, 6, "MISMATCH window")

    def test_agree(self):
        record = dict(host=16, line=[.1, .9], trained=7)
        again = dict(line=[.1, .9], labels=3, own=[2, 2], errors=[.5])
        replay.agree(16, record, again, {1000: .5})
        refuses(self, "line", replay.agree, 16, dict(record, line=[.1, .91]), again, {1000: .5})
        refuses(self, "labels", replay.agree, 16, dict(record, trained=8), again, {1000: .5})
        refuses(self, "error", replay.agree, 16, record, again, {1000: .51})
        # At 256 drawers rounding needs much room for a while, and some from then on.
        for at, fine, wrong in ((2435496, .5, .50001), (2896309, .26, .24), (5792619, .26, .24), (6888623, .46, .45)):
            replay.agree(256, record, again, {at: fine})
            refuses(self, "error", replay.agree, 256, record, again, {at: wrong})
        replay.mostly([{5: 0.}, {5: 1e-9}, {5: .09}])
        refuses(self, "most items", replay.mostly, [{5: 0.}, {5: .01}, {5: .02}])

    def test_every_block(self):
        """A score changed in one block between two doublings is refused."""
        stream, v = made_up(16, 40000, 5), dict(host=16, looked=9000, selected=[16, 17])
        where = replay.places(16, stream)
        again = replay.item(16, stream, where, v, [], [9514, 16000, 19027, 30001])
        v.update(line=again["line"], trained=again["labels"] + sum(again["own"]))
        rows = [[at, 0, 0, 0, 0, 0, [], [[16, 0, 0, d], [0, 0, 0, .5]]] for at, d in zip((9514, 16000, 19027, 30001), again["errors"])]
        r = dict(blocks=[[8000, 0, 0, 0, 0, 0, [], [[16, 0, 0, .7]]], *rows[:3]], final=rows[3])
        saved = tables.scored(r, v)
        self.assertEqual([*saved], [9514, 16000, 19027, 30001], "MISMATCH blocks")
        replay.agree(16, v, again, saved)
        rows[2][7][0][3] *= 1.0001
        refuses(self, "error of item 16 at 19027", replay.agree, 16, v, again, tables.scored(r, v))

    def test_watched(self):
        # Handle 16 is labelled at steps 3, 6 and 10. At 16 drawers the window is four steps.
        pairs = [0]*12
        for t, p in ((1, 34), (3, 32), (5, 35), (6, 33), (10, 32)):
            pairs[t] = p
        stream = array("B", pairs)
        where = replay.places(16, stream)
        # Its own failure at 3 is seen from 6 and its opening at 6 from 10, just inside the window.
        # Handle 17 failed at 1, seen from 3, and opened at 5, seen from 6.
        v = dict(host=16, born=0, looked=10)
        self.assertEqual(replay.watched(16, stream, where, v), 1, "MISMATCH examples")
        self.assertEqual(replay.watched(16, stream, where, dict(v, looked=7)), 0, "MISMATCH examples")


class Lengths(unittest.TestCase):
    def shown(self, blocks, end, items=()):
        r = dict(blocks=[block(*b) for b in blocks], items=[])
        return tables.shown(16, 1, "oracle", r, list(items), end)

    def test_shorter(self):
        # The error falls under 0.0063 at the check at 32,000, returns and falls again at 128,000.
        blocks = [(16000, .1), (32000, .001), (38054, .1), (64000, .1), (128000, .001), (152218, .001)]
        for end, T, fine, last in ((42000, 32000, 32000, 32000), (48054, 32000, None, 32000), (138000, 128000, 128000, 128000),
                                   (137999, None, None, 64000)):
            out = self.shown(blocks, end)
            self.assertEqual((out["T"], out["fine"], out["check"]), (T, fine, last), f"MISMATCH at {end}")

    def test_grown(self):
        def v(part, kind, copy, admitted, looked):
            return dict(part=part, kind=kind, copy=copy, admitted=admitted, looked=looked)
        items = [v(0, "convention", 0, 1000, 5000), v(0, "convention", 1, 1000, 4000), v(2, "sticking", 0, 3000, None)]
        out = tables.grown(16, items, 4500)
        self.assertEqual((out["items"], out["convention_copies"], out["missed"], out["not_ready"], out["admission_steps"], out["last_admission"]),
                         (3, 1, 4, 5, 2, 3000), "MISMATCH counts")
        self.assertEqual(tables.grown(16, items, 2999)["items"], 2, "MISMATCH an item from later")
        self.assertEqual(tables.grown(16, items, 3999)["not_ready"], 6, "MISMATCH a look from later")


class Heads(unittest.TestCase):
    def test_step_alone(self):
        """Four numbers for a head against one for each weight."""
        for kind in ("convention", "sticking"):
            again = check.alone(16, kind, [500, 2000])
            for a, b in zip(tables.expected(16, kind, [500, 2000]), (again[500], again[2000]), strict=True):
                self.assertAlmostEqual(a, b, 9, "MISMATCH heads")

    def test_start(self):
        # Before any label a head answers one half, so it misses by the spread of its belief. With
        # a pull of the drawer at one step in N the variance of 1 - (1 - 1/N)^g goes to 1/12.
        self.assertAlmostEqual(tables.expected(256, "sticking", [0])[0], 1/12, 3, "MISMATCH start")

    def test_one_program(self):
        tables.one({"a"})
        refuses(self, "programs", tables.one, {"a", "b"})


class Check(unittest.TestCase):
    def test_views(self):
        # Handle 16 at 16 drawers, pulled every ten steps. The last pull before each step
        # is 1 to 10 steps back: four of them to N/4, four to N/2 and two to N.
        data = check.Pulls("B", [32 if t % 10 == 0 else 0 for t in range(20001)])
        data.index()
        view = check.views(16, data, 16, [19999])[0]
        # The window begins eight steps after a pull, so two of its 8,192 steps are left over.
        self.assertEqual([sum(j == k for j, _ in view) for k in range(6)], [4*819, 4*819, 2*819 + 2, 0, 0, 0], "MISMATCH bins")
        self.assertAlmostEqual(view[2][1], 1/16, 12, "MISMATCH belief after one step")

    def test_jumps(self):
        """The fast way against the plain one, for a sticking drawer and a convention."""
        data = check.Pulls("B", made_up(16, 40000, 7))
        data.index()
        for host, chosen in ((16, [16, 17]), (3, [0, 1, 5]), (3, [])):
            v = dict(host=host, looked=5000, selected=chosen, line=[0., 0.])
            with patch.object(check, "isclose", return_value=True):
                one, other = check.jumped(16, data, v, [20000, 40000]), check.plainly(16, data, v, [20000, 40000])
            check.same(16, one, other)
            self.assertGreater(sum(w[0] for w in one[0][1]), 8000, "MISMATCH steps")
            one[0][0][0][1] *= 1.001
            refuses(self, "jumps", check.same, 16, one, other)

    def test_within(self):
        """Each table names the streams it is about, and heads.csv has no row twice."""
        def text(name, *of):
            return "drawers,seed,kind,check\n" + "".join(f"{n},{seed},sticking,1000\n" for n, seed in of)
        jobs, own = [(256, 1), (64, 1)], {}
        def opened(path, newline=None):
            return io.StringIO(text(path.stem, *own.get(path.stem, [(256, 1)] if path.stem in ("seeds", "causes") else jobs)))
        with patch.object(check, "open", opened, create=True):
            check.within(jobs)
            for name, of in (("seeds", jobs), ("causes", jobs), ("gaps", [*jobs, (64, 2)]), ("items", [(256, 1)])):
                own = {name: of}
                refuses(self, f"streams of {name}", check.within, jobs)
            own = dict(heads=[(16, 1), (16, 1)])
            with patch.object(check, "json", Mock(loads=Mock(side_effect=ValueError("MISMATCH accepted a second row of heads.csv")))):
                refuses(self, "heads.csv has a row twice", check.heads)

    def test_examples(self):
        # As in test_watched: failure at 3 seen from 6, opening at 6 from 10; handle 17 at 1 and 5.
        pairs = [0]*12
        for t, p in ((1, 34), (3, 32), (5, 35), (6, 33), (10, 32)):
            pairs[t] = p
        data = check.Pulls("B", pairs)
        data.index()
        v = dict(host=16, born=0, looked=10)
        self.assertEqual(check.examples(16, data, v), 1, "MISMATCH examples")
        self.assertEqual(check.examples(16, data, dict(v, looked=7)), 0, "MISMATCH examples")


class Runner(unittest.TestCase):
    def test_commands(self):
        look.check_commands()
        for arm in look.arms:
            self.assertEqual(look.settings["commands"][arm].split(), check.words(256, arm), f"MISMATCH command of {arm}")
        for arm, old, new in (("found-half", " 128 ", " 512 "), ("supplied", "look=1024", "look=512"), ("oracle", "38935", "38936")):
            changed = copy.deepcopy(look.settings)
            changed["commands"][arm] = changed["commands"][arm].replace(old, new)
            with patch.object(look, "settings", changed):
                refuses(self, "command", look.check_commands)

    def test_seeds_once(self):
        with patch("sys.argv", ["look.py", "--phase", "first", "--seeds", "20031", "20031"]), patch("sys.stderr"), \
                patch.object(look, "check_commands", side_effect=AssertionError("MISMATCH accepted a seed twice")):
            self.assertRaises(SystemExit, look.main)

    def test_stop(self):
        def record(command, result, program="p", sha="s"):
            return dict(program=program, command=command, sha256=sha, result=result, inputs=look.fresh.digest([program, command, sha]),
                        checksum=look.fresh.checksum(result))

        def ready(*times, made_by=None, **changed):
            own = {}
            for seed, T in zip(look.seeds(), times, strict=True):
                own[f"{seed}/stream.json"] = record(look.generator(seed), {})
                own[f"{seed}/supplied.json"] = None if T == "none" else record(look.command(seed, "supplied"), dict(T=T))
            own["20032/supplied.json"].update(changed)
            with patch.object(look.fresh, "load", side_effect=lambda path: own[f"{path.parent.name}/{path.name}"]):
                return look.ready(made_by)
        self.assertTrue(ready(5, None, 5, made_by="p"), "MISMATCH two of three arrive")
        self.assertFalse(ready(None, 5, None), "MISMATCH one of three arrives")
        refuses(self, "the handed items", ready, 5, 5, "none")
        with self.assertRaisesRegex(ValueError, "MISMATCH programs", msg="MISMATCH accepted another program"):
            ready(5, 5, 5, made_by="q")
        for k, v in dict(command=["x"], sha256="t", result=dict(T=6)).items():
            with self.assertRaisesRegex(ValueError, "MISMATCH record", msg=f"MISMATCH accepted another {k}"):
                ready(5, 5, 5, **{k: v})


if __name__ == "__main__":
    unittest.main()
