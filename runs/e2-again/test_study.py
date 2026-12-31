"""Exact fixtures only. Learners run on one short stream to compare one command with another, never
to judge an error. Spoilt copies of records go to a temporary folder. Three learners run side by side at most."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

import check
import rule
import study as s
import tables as t

BEFORE, AFTER = 150000, 120000


def rows(finest, before=(1, 1, 1), D=(1., 1., 1.), **more):
    return [dict(seed=i, finest=a, fine=a, T=a, before_finest=b, D=d, second_half=d, missed=0, not_ready=0, coin_items=0,
                 wrongly_removed=0, copies_made=0, ready=5, **more) for i, (a, b, d) in enumerate(zip(finest, before, D))]


both = ("script", rule), ("check", check)


class Rule(unittest.TestCase):
    def test_early(self):
        old = rows([8, 8, 8])
        for own, says in ((rows([8, 8, 8]), "yes"), (rows([7, 8, 1]), "yes"), (rows([7, 7, 9]), "cannot tell"), (rows([9, 9, 1]), "no"),
                          (rows([None, 7, 7]), "cannot tell"), (rows([None, None, 7]), "no"), (rows([7, 7, 7], (1, None, 1)), "cannot tell")):
            for name, module in both:
                self.assertEqual(module.early(own, old)["says"], says, f"MISMATCH {name} {[r['finest'] for r in own]}")
        for _, module in both:
            missed = module.early(rows([None, 7, 7]), rows([None, 8, 8]))
            self.assertEqual((missed["says"], missed["tied"]), ("cannot tell", 1), "MISMATCH two misses tie and do not recover")
            with self.assertRaises(ValueError):
                module.early(rows([1, 1]), rows([1, 1]))

    def test_fresh(self):
        most = s.settings["rule"]["fresh_ratio"]
        for own, yes in (([1189, 1189, 9999], True), ([1190, 1190, 1], False), ([None, None, 1], False)):
            for name, module in both:
                self.assertEqual(module.fresh(rows(own), rows([1000]*3), most)["not_late"], yes, f"MISMATCH {name} {own}")

    def test_keeps(self):
        old = rows([8, 8, 8])
        for change, fails in (({}, []), (dict(ready=6), ["ready"]), (dict(ready=None), ["ready"]), (dict(copies_made=1), ["copies_made"]),
                              (dict(coin_items=1), ["coin_items"]), (dict(wrongly_removed=1), ["wrongly_removed"]), (dict(D=1.4), ["D"]), (dict(D=1.3), [])):
            new = rows([8, 8, 8])
            new[1].update(change)
            for name, module in both:
                out = module.keeps(new, old, 1.1)
                self.assertEqual((out["fails"], out["yes"]), (fails, not fails), f"MISMATCH {name} {change}")

    def test_arrival(self):
        blocks = [[1000, .1], [2000, .3], [4000, .2], [8000, .2]]
        for pin, first in ((.25, 4000), (.2, None), (.5, 1000)):
            self.assertEqual(check.arrival(blocks, pin), first, f"MISMATCH arrival at {pin}")


class Counts(unittest.TestCase):
    def test_items(self):
        """Handles 0 to 7 are the first group and 16 and 17 the first sticking drawer at 16 drawers."""
        n = 16
        # No item yet for the sticking drawers. The first item of the first group had a wrong pull.
        events = [[1000, 0, 0], [2000, 8, 1], [4000, 1, 1], [5000, 3, 2]]
        choices = [[1000, 0, [*range(8), 30]], [2000, 8, [*range(8, 16)]], [4000, 1, [*range(8)]], [5000, 3, [*range(7)]]]
        survivors = [dict(host=h, born=b, looked=b, selected=c) for b, h, c in choices[1:]]
        r = dict(growth=dict(events=events, refused=0, refusals_by_host=[]), choices=choices, removals=[[3000, 0, 1000, None]], items=survivors)
        for name, count in ("script", t.items), ("check", check.items):
            out = count(n, r, list(range(n)), 0, set())
            told = {k: out[k] for k in ("made", "copies_made", "corrected", "wrongly_removed", "stale_removed", "ready_convention", "ready", "missed", "wrong_choices", "short_choices")}
            self.assertEqual(told, dict(made=4, copies_made=1, corrected=1, wrongly_removed=0, stale_removed=0, ready_convention=4000, ready=None, missed=4,
                                        wrong_choices=1, short_choices=1), f"MISMATCH {name}")
            right = dict(r, choices=[[1000, 0, [*range(8)]], *choices[1:]])
            self.assertEqual(count(n, right, list(range(n)), 0, set())["wrongly_removed"], 1, f"MISMATCH {name} a right item that goes")


class Program(unittest.TestCase):
    def test_short(self):
        n, seed = 16, s.seeds[0]
        data = subprocess.check_output([s.exe, "--generate-change", str(n), "4", str(seed), str(BEFORE), str(AFTER)])
        plain = subprocess.check_output([s.exe, "--generate", str(n), "4", str(seed), str(BEFORE)])
        base = s.change.settings["commands"][str(n)]["lean"].split()
        faster = "step=centred stale=remove evidence=chosen"

        def go(own, alone=False):
            keys = {w.split("=")[0] for w in own.split()}
            words = [w for w in base if w.split("=")[0] not in keys]
            command = [s.exe, str(n), "4", str(seed), str(BEFORE if alone else AFTER), *words, *own.split()]
            done = subprocess.run(command, input=plain if alone else data, capture_output=True)
            return json.loads(done.stdout) if done.returncode == 0 else done.stderr.decode()

        kept = f"change={BEFORE}:kept"
        with ThreadPoolExecutor(3) as pool:
            fine, usual, alone, old, narrow = pool.map(lambda own: go(*own), (
                (f"{faster} watch=again grid=16 {kept}",), (f"{faster} watch=again {kept}",), (f"{faster} watch=again grid=16", True),
                (f"step=centred stale=remove grid=16 {kept}",), (f"{faster} watch=waiting {kept}",)))
            refused = list(pool.map(go, own := {
                f"{faster} watch=again {kept.replace('kept', 'deleted')}": "evidence is kept only where",
                f"{faster} watch=again {kept.replace('kept', 'means')}": "evidence is kept only where",
                f"evidence=chosen watch=waiting {kept}": "evidence is kept only where",
                f"{faster} {kept}": "evidence is kept only where",
                f"stale=remove watch=again {kept}": "watching while waiting needs kept evidence",
                "evidence=chosen watch=again": "handles that look again need stale items to go",
                f"{faster} watch=again after=10": "stale with after",
                f"{faster} watch=again heads=look": "stale with after or a rule for looks",
                f"{faster} watch=again copies=both": "keeping evidence needs",
                f"{faster} watch=again wrong=0@1000:3": "chooses no wrong pull"}))
        self.assertEqual(s.moved(fine, usual), [], "MISMATCH the finer grid changed a run")
        self.assertEqual((set(fine) - set(usual), set(fine["before"]) - set(usual["before"])), ({"finest", "checks"},)*2, "MISMATCH fields of the grid")
        self.assertEqual(s.moved(fine["before"], alone), [], "MISMATCH the part before the change")
        self.assertTrue(alone["checks"] and fine["before"]["checks"] == alone["checks"], "MISMATCH the finer grid before the change")
        self.assertEqual(fine["before"]["finest"], alone["finest"], "MISMATCH the arrival before the change")
        self.assertNotIn("choices", old, "MISMATCH choices without kept evidence")
        self.assertEqual([c[:2] for c in fine["choices"]], [e[:2] for e in fine["growth"]["events"]], "MISMATCH a choice for each item")
        self.assertTrue(any(at > BEFORE for at, *_ in fine["choices"]), "MISMATCH too short a stream to make items after the change")
        self.assertNotEqual(fine["growth"], narrow["growth"], "MISMATCH looking again changes nothing")
        for (words, why), said in zip(own.items(), refused):
            self.assertIn(why, said if isinstance(said, str) else "", f"MISMATCH {words} is not refused for this reason")


class Spoilt(unittest.TestCase):
    """check.py refuses records, replays and tables that lack what it is there to read."""
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        for name in ("16-20031", "replay"):
            shutil.copytree(check.root / name, self.root / name)
        patch = mock.patch.object(check, "root", self.root)
        patch.start()
        self.addCleanup(patch.stop)

    def spoil(self, name, change):
        path = self.root / name
        whole = path.read_text()
        record = json.loads(whole)
        change(record)
        path.write_text(json.dumps(record))
        self.addCleanup(path.write_text, whole)
        return lambda: path.write_text(whole)

    def test_records(self):
        job = 16, 20031, "changed"
        self.assertEqual(len(check.one(job)[0]), 7, "MISMATCH the whole records")

        def coarse(r):
            usual = {b[0] for b in r["result"]["blocks"]}
            r["result"].update(checks=[c for c in r["result"]["checks"] if c[0] in usual], finest=r["result"]["fine"])

        def grown(r):
            r["result"]["items"][-1]["selected"].append(31)

        def late(r):
            r["result"]["before"]["items"][0]["looked"] += 1

        def earlier(own):
            return lambda r: own(r["result"]["before"])
        for change, why in ((coarse, "the checks of the finer grid"), (lambda r: r["result"].pop("checks"), "the checks of a run"),
                            (lambda r: r["result"].pop("choices"), "choices of"), (grown, "keeps its pulls"), (late, "keeps its pulls"),
                            (lambda r: r["result"].update(before=None), "the part before the change of"),
                            (earlier(lambda b: b.update(choices=[])), "the choices before the change"),
                            (earlier(lambda b: b["choices"].pop()), "the choices before the change"),
                            (earlier(lambda b: b["items"].pop(0)), "the items at the change"),
                            (earlier(lambda b: b["growth"]["events"].pop()), "the items made before"),
                            (earlier(lambda b: b["removals"].append([1, 1, 1, None])), "the items gone before")):
            back = self.spoil("16-20031/changed-again.json", change)
            with self.assertRaisesRegex(ValueError, why, msg=f"MISMATCH spoilt: {why}"):
                check.one(job)
            back()

    def test_convicted(self):
        """An item of the first group that was there at the change and went after it. Later counts do not need it."""
        def gone(r):
            items = r["result"]["before"]["items"]
            self.assertEqual((items[0]["host"], items[0]["born"]), (1, 31000), "MISMATCH the item of the case")
            items.pop(0)
        for change, why in ((lambda r: r["result"]["before"].update(choices=[]), "the choices before the change"), (gone, "the items at the change")):
            back = self.spoil("16-20031/shifted-again.json", change)
            with self.assertRaisesRegex(ValueError, why, msg=f"MISMATCH spoilt: {why}"):
                check.one((16, 20031, "shifted"))
            back()

    def test_replays(self):
        name = "replay/16-20031/usual-waiting.json"
        program = json.loads((self.root / name).read_text())["program"]
        self.assertEqual(len(check.replays(program)), 1, "MISMATCH the whole replays")
        for change, why in ((lambda r: r["command"].append("grid=16"), "replay 16"), (lambda r: r.update(sha256=""), "replay 16"),
                            (lambda r: r["result"].update(same=False), "repeats"), (lambda r: r.update(commit="0"*40), "since its replay")):
            back = self.spoil(name, change)
            with self.assertRaisesRegex(ValueError, why, msg=f"MISMATCH spoilt: {why}"):
                check.replays(program)
            back()
        (self.root / name).unlink()
        with self.assertRaisesRegex(ValueError, "MISMATCH replays"):
            check.replays(program)

    def test_tables(self):
        expected = {(16, 1): dict(made=2), (16, 2): dict(made=2)}
        for seeds, good in (((1, 2), True), ((2, 1), True), ((1, 1), False), ((1,), False), ((1, 2, 2), False)):
            (self.root / "own.csv").write_text("drawers,seed,made\n" + "".join(f"16,{seed},2\n" for seed in seeds))
            if good:
                check.filled("own.csv", expected, ("drawers", "seed"))
            else:
                with self.assertRaisesRegex(ValueError, "rows of own.csv", msg=f"MISMATCH rows {seeds}"):
                    check.filled("own.csv", expected, ("drawers", "seed"))


if __name__ == "__main__":
    unittest.main()
