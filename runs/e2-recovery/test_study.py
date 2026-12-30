"""Exact fixtures only. No learner jobs, and output files only in a temporary directory."""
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
        """The programs and lib/ as they are, in a repository of their own with made-up edits."""
        def git(*args):
            return s.git("-c", "user.name=test", "-c", "user.email=test", "-c", "commit.gpgsign=false", *args)

        def commit(**files):
            for path, text in files.items():
                Path(path).parent.mkdir(parents=True, exist_ok=True)
                Path(path).write_text(text) if text is not None else Path(path).unlink()
            git("add", "-A")
            git("commit", "-q", "-m", "test")
            return git("rev-parse", "HEAD")

        def edit(path):
            return {path: (Path(path).read_text() if Path(path).exists() else "") + "\n"}

        def record(made):
            return {"choose/20031/stream.json": json.dumps(dict(commit=made))}

        def accepted(why):
            with self.subTest(why):
                try:
                    self.assertEqual(s.saved(selection, inputs, "5"), choice, f"MISMATCH choice {why}")
                except ValueError as error:
                    self.fail(f"MISMATCH refused a choice {why}: {error}")

        def refused(why, says, compiler="5"):
            with self.subTest(why), self.assertRaisesRegex(ValueError, f"MISMATCH .*{says}", msg=f"MISMATCH accepted {why}"):
                s.saved(selection, inputs, compiler)

        inputs = ["lib", "bin/dune", "bin/e2.ml", "bin/e2_recovery.ml", "study.py"]
        selection = Path("selection.json")
        root = Path.cwd()
        self.addCleanup(os.chdir, root)
        with tempfile.TemporaryDirectory() as folder:
            os.chdir(folder)
            for path in (*root.glob("lib/*.ml"), *root.glob("lib/*.mli"), *(root / p for p in ("lib/dune", *inputs[1:4]))):
                target = path.relative_to(root)
                target.parent.mkdir(exist_ok=True)
                target.write_bytes(path.read_bytes())
            git("init", "-q", "-b", "main")
            older = commit(**{"study.py": ""})
            made = commit(**edit("lib/speech.ml"))
            choice = dict(code=s.digest([git("ls-tree", "-r", made, "--", *inputs), "5"]))
            text = json.dumps(choice)

            # An older run left the record of a choosing run that the new one has replaced.
            commit(**record(older))
            commit(**{"selection.json": text})
            accepted("committed before its records")
            commit(**record(made))
            accepted("committed separately from its records")
            whole = git("rev-parse", "HEAD")
            later = commit(**edit("lib/drawer.ml"))
            commit(**record(later))
            accepted("after a later pilot")

            git("reset", "-q", "--hard", made)
            commit(**edit("lib/drawer.ml"))
            commit(**{"selection.json": text}, **record(made))
            accepted("committed after an unused module changed")

            # A merge that keeps none of the branch on which the choice was made.
            git("reset", "-q", "--hard", older)
            commit(**edit("lib/drawer.ml"))
            git("merge", "-q", "--no-edit", "-s", "ours", made)
            commit(**{"selection.json": text})
            accepted("made on a merged branch")

            for path in ("lib/speech.ml", "lib/drawer.ml", "lib/new.ml", "lib/new.mli"):
                git("reset", "-q", "--hard", whole)
                commit(**edit(path))
                accepted(f"after {path} changed")
            git("reset", "-q", "--hard", whole)
            commit(**{"lib/drawer.ml": None})
            accepted("after lib/drawer.ml went")
            # The programs reach linear.ml through three other modules, and name array.ml,
            # which is new.
            for path in ("lib/recovery.ml", "lib/linear.ml", "lib/linear.mli", "lib/dune", "bin/dune", "bin/e2_recovery.ml", "study.py", "lib/array.ml"):
                git("reset", "-q", "--hard", whole)
                commit(**edit(path))
                refused(path, f"choice from the code at {made}, .* changed: {path}$")
            git("reset", "-q", "--hard", whole)
            commit(**{"lib/growth.ml": None})
            refused("a lost lib/growth.ml", "changed: lib/growth.ml$")
            git("reset", "-q", "--hard", whole)
            refused("another compiler", "no commit has the code", compiler="6")
            selection.write_text(json.dumps(dict(choice, winner="b")))
            refused("an uncommitted choice", "commit the choice")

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
