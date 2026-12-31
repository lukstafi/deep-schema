"""When the climb and grouping studies refuse their committed choices. No learner jobs. Run
under opam exec from the checkout's root. A new choice needs a new commit in the calls below,
as in runs/README.md. Each study's own command line runs in a temporary clone that holds
the code of its choice, with made-up commits on top. The clone needs the whole history. The
search for that code has its own test in runs/e2-recovery/test_study.py.
"""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

real = subprocess.check_output


def output(command, **options):
    # The compiler of the choices, so that the files alone decide.
    if command == ["ocamlc", "-version"]:
        return "5.5.1\n"
    # A stream of the right length. No learner reads it.
    if "--generate" in command:
        return bytes(65536*int(command[2]) + 1)
    return real(command, **options)


def load(name):
    spec = importlib.util.spec_from_file_location(name, f"runs/e2-{name}/study.py")
    study = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(study)
    return study


def git(*args):
    return real(["git", "-c", "user.name=test", "-c", "user.email=test", "-c", "commit.gpgsign=false", *args], text=True).strip()


def commit(*paths, text="\n"):
    """Add text to the files, creating those that are not there."""
    for path in map(Path, paths):
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a") as f:
            f.write(text)
    git("add", "-A")
    git("commit", "-q", "-m", "test")


class Saved(unittest.TestCase):
    def check(self, name, made, unused, used, today):
        """made is a commit with the code of the choice. The study does not use the files in
        unused. It uses those in used, and those in today have changed since the choice."""
        study = load(name)
        text = study.selection.read_text()
        choice = json.loads(text)
        chosen = choice["fit"]["parameters"] if name == "climb" else choice["winner"]
        root = Path.cwd()
        self.addCleanup(os.chdir, root)
        stream = study.root / "choose/64-20031/stream.json"
        batch = (study if name == "climb" else study.climb).batch

        def report():
            """What the report would run on, or the refusal."""
            with (patch.object(subprocess, "check_output", output), patch("sys.argv", ["study.py", "--phase", "report"]),
                  patch.object(study, "tables") as tables):
                try:
                    study.main()
                except ValueError as error:
                    return str(error)
            return chosen if chosen in tables.call_args.args else tables.call_args

        def pilot():
            """What a choosing run of the code as it is now leaves for its first stream."""
            with (patch.object(subprocess, "check_output", output), patch("sys.argv", ["study.py", "--phase", "choose"]),
                  patch.object(study, "choose", lambda *_: batch("choose", 64, 20031, {}, False))):
                study.main()
            return json.loads(stream.read_text())

        def refused(why):
            answer = str(report())
            self.assertRegex(answer, "^MISMATCH choice from the code at ", f"MISMATCH {name} accepted {why}")
            start, _, changed = answer.partition(", since when these changed: ")
            found = start.split()[-1]
            self.assertEqual(git("diff", "--name-only", made, found, "--", "lib", "bin", str(study.root / "study.py")), "",
                             f"MISMATCH {name} code named for {why}")
            return changed.split()

        with tempfile.TemporaryDirectory() as folder:
            real(["git", "clone", "-q", "--shared", str(root), folder])
            os.chdir(folder)
            with self.subTest("today"):
                changed = refused("today's code")
                self.assertLessEqual(set(today), set(changed), f"MISMATCH {name} files named today")
                self.assertFalse(set(unused) & set(changed), f"MISMATCH {name} unused file named today")

            git("checkout", "-q", "--detach", made)
            self.assertEqual(pilot()["result"]["code"], choice["code"], f"MISMATCH {name} code of the choice")
            record = stream.read_text()
            git("reset", "-q", "--hard")
            study.selection.unlink(missing_ok=True)
            commit("lib/speech.ml")
            commit(study.selection, text=text)
            with self.subTest("the choice committed apart, after an unused module changed"):
                self.assertEqual(report(), chosen, f"MISMATCH {name} refused a choice committed apart")
            stream.write_text(record)
            commit("lib/speech.ml")
            with self.subTest("its records committed later"):
                self.assertEqual(report(), chosen, f"MISMATCH {name} refused a choice with its records")
            later = git("rev-parse", "HEAD")
            new = pilot()
            self.assertEqual(new["commit"], later, f"MISMATCH {name} commit of the later pilot")
            self.assertNotEqual(new["result"]["code"], choice["code"], f"MISMATCH {name} code of the later pilot")
            commit()
            with self.subTest("a later pilot"):
                self.assertEqual(report(), chosen, f"MISMATCH {name} refused a choice after a later pilot")
            whole = git("rev-parse", "HEAD")
            for path in unused:
                git("reset", "-q", "--hard", whole)
                commit(path)
                with self.subTest(path):
                    self.assertEqual(report(), chosen, f"MISMATCH {name} refused a choice after {path} changed")
            for path in used:
                git("reset", "-q", "--hard", whole)
                commit(path)
                with self.subTest(path):
                    self.assertEqual(refused(path), [path], f"MISMATCH {name} files named for {path}")
            git("reset", "-q", "--hard", whole)
            study.selection.write_text(text + "\n")
            with self.subTest("an uncommitted choice"):
                self.assertEqual(report(), "MISMATCH commit the choice before reporting", f"MISMATCH {name} accepted an uncommitted choice")
            os.chdir(root)

    # The programs name recovery.ml themselves and reach linear.ml through other modules.
    def test_climb(self):
        self.check("climb", "1e4c495", ["lib/drawer.ml", "lib/new.ml", "bin/e2_grouping.ml", "runs/e2-grouping/study.py"],
                   ["lib/recovery.ml", "lib/linear.ml", "bin/e2_recovery.ml", "runs/e2-recovery/study.py", "runs/e2-climb/settings.json"],
                   ["lib/growth.ml", "lib/recovery.ml", "bin/e2_recovery.ml"])

    def test_grouping(self):
        """The study runs the climb study's code with the climb study's choice."""
        self.check("grouping", "e35c57e", ["lib/drawer.ml", "lib/new.ml", "runs/e2-climb/regenerate.sh"],
                   ["lib/recovery.ml", "lib/linear.ml", "bin/e2_grouping.ml", "runs/e2-climb/study.py", "runs/e2-climb/selection.json"],
                   ["lib/growth.ml", "bin/e2.ml"])


if __name__ == "__main__":
    unittest.main()
