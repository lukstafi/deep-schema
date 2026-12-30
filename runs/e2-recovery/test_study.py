"""Exact fixtures only. No learner jobs, and output files only in a temporary directory."""
import contextlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import study as s


class Study(unittest.TestCase):
    def test_seeds(self):
        for bad in (20031, 20041, 20101):
            with self.assertRaisesRegex(ValueError, "MISMATCH seed", msg="MISMATCH seed"):
                s.check_seeds(s.settings["choose"], [bad, 20052, 20053, 20054, 20055])

    def test_choice(self):
        def scored(d):
            return dict(blocks=[dict(selection=d)])

        runs = [dict(a=scored(0.2), b=scored(0.1), c=None),
                dict(a=scored(0.2), b=scored(0.3), c=scored(0.0))]
        self.assertEqual(s.best(dict(a=1, b=2, c=3), runs)["winner"], "a", "MISMATCH choice")
        for code, clean in (("old", True), ("new", False)):
            with self.assertRaisesRegex(ValueError, "MISMATCH commit", msg="MISMATCH gate"):
                s.committed(dict(code="new"), code, clean)

    def test_saved(self):
        """Files of the study and of lib/ as they are, with made-up versions."""
        lib = sorted(map(str, Path("lib").glob("*.ml")))
        inputs = [*lib, "lib/dune", "bin/dune", "bin/e2.ml", "bin/e2_recovery.ml", "runs/e2-recovery/study.py"]
        trees = {}

        def git(verb, *args):
            if verb == "ls-tree":
                return "\n".join(f"100644 blob {v}\t{p}" for p, v in trees[args[1]].items())
            return {("status", "selection"): trees["status"], ("log", "selection"): "chosen",
                    ("show", "chosen:record"): json.dumps(dict(commit="made"))}[verb, args[-1]]

        def saved(status="", compiler="5", **edits):
            old = dict.fromkeys(inputs, "a")
            new = {**old, **edits.get("to", {})}
            trees.update(made=old, HEAD={p: v for p, v in new.items() if v}, status=status)
            choice = dict(code=s.digest([git("ls-tree", "-r", "made"), "5"]))
            Path("selection").write_text(json.dumps(choice))
            # A pilot on later code left this one.
            Path("record").write_text(json.dumps(dict(commit="HEAD")))
            self.assertEqual(s.saved(Path("selection"), Path("record"), inputs, compiler), choice, "MISMATCH saved choice")

        def used(files, programs, real=s.used):
            with contextlib.chdir(root):
                return real(files, programs)

        root = os.getcwd()
        with (tempfile.TemporaryDirectory() as folder, contextlib.chdir(folder), patch.object(s, "git", git), patch.object(s, "used", used)):
            saved()
            for path, version in (("lib/speech.ml", "b"), ("lib/drawer.ml", None), ("lib/new.ml", "b"), ("lib/new.mli", "b")):
                saved(to={path: version})
            # The programs reach linear.ml through three other modules. The last two are named
            # by a program or module but gone, or new.
            for path, version in (("lib/recovery.ml", "b"), ("lib/linear.ml", "b"), ("lib/linear.mli", "b"), ("lib/dune", "b"), ("bin/dune", "b"),
                                  ("bin/e2_recovery.ml", "b"), ("runs/e2-recovery/study.py", "b"), ("lib/growth.ml", None), ("lib/array.ml", "b")):
                with self.assertRaisesRegex(ValueError, f"MISMATCH choice from .* changed: {path}$", msg=f"MISMATCH accepted {path}"):
                    saved(to={path: version})
            for wrong, says in ((dict(status=" M selection.json"), "commit the choice"), (dict(compiler="6"), "not from the code")):
                with self.assertRaisesRegex(ValueError, f"MISMATCH .*{says}", msg=f"MISMATCH accepted {wrong}"):
                    saved(**wrong)

    def test_support(self):
        for n, total, half in ((64, 121, 60), (256, 32, 16)):
            labels = (65536*n//32)/(2*n)
            support = labels * (1 - (1 - 1/(2*n))**16)
            self.assertEqual((labels, round(support), round(support/2)),
                             (1024, total, half), "MISMATCH window support")

    def test_failure(self):
        failed = dict(failed=17, blocks=[])
        kind = dict(head=0.25, item=0.25, idle=dict(variance=0))
        block = dict(D=0.25, coin=0.25, convention=kind, sticking=kind,
                     gaps=[[1, 0.25]]*5)
        complete = dict(failed=None, blocks=[block])
        runs = [(1, dict(idle=complete, key=complete, partial=complete)),
                (2, dict(idle=complete, key=complete, partial=failed))]
        with patch.object(s, "write") as write:
            s.tables(runs)
        rows, summary = [call.args[1] for call in write.call_args_list]
        self.assertEqual(rows[-1], dict(seed=2, arm="partial", failed_at=17))
        self.assertEqual(summary[0]["D"], 0.25)
        self.assertNotIn("D", summary[-1], "MISMATCH survivor mean")
        self.assertEqual(summary[-1], dict(arm="partial", failed=1), "MISMATCH failure")

    def test_score(self):
        b = dict(steps=s.steps, samples=20972, convention=dict(head=0.25),
                 sticking=dict(head=0.5), coin=0, D=0.25, gaps=[[160000, 0]])
        s.supplied["validate"](64, "plain", b)
        with self.assertRaisesRegex(ValueError, "MISMATCH scoring", msg="MISMATCH score"):
            s.supplied["validate"](64, "plain", dict(b, D=0.125))

    def test_anchor(self):
        folder = s.supplied["root"] / "choose" / "64-20031"
        for arm, name in (("shared", "plain"), ("pair", "pair")):
            record = json.loads((folder / f"{arm}-0.1.json").read_text())
            block = record["result"]["blocks"][0]
            sha = record["sha256"]
            s.anchor(20031, name, sha, block)
            with self.assertRaisesRegex(ValueError, "MISMATCH "+arm,
                                        msg="MISMATCH "+arm+" block"):
                s.anchor(20031, name, sha, dict(block, D=-1))
            if arm == "shared":
                with self.assertRaisesRegex(ValueError, "MISMATCH shared",
                                            msg="MISMATCH shared digest"):
                    s.anchor(20031, name, "wrong", block)
            else:
                s.anchor(20031, name, "one-budget digest", block)

    def test_fresh_groups(self):
        def fake(phase, seed, jobs, resume):
            self.assertFalse(resume, "MISMATCH fresh grouping")
            return {k: dict(blocks=[dict(selection=0.1)]) for k in jobs}

        with patch.object(s, "batch", fake), patch.object(s, "save"), patch.object(
                s, "code", "test", create=True):
            s.choose(False, False)

    def test_resume(self):
        path = Mock()
        path.is_symlink.return_value = False
        path.stat.return_value.st_nlink = 1
        path.read_text.return_value = '{"inputs":"a","result":{},"checksum":"wrong"}'
        self.assertIsNone(s.e2["reusable"](path, "a"))


if __name__ == "__main__":
    unittest.main()
