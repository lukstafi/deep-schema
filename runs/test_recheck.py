"""Plant a difference for each question that recheck.py answers. A shell script stands in for the
learner and another for dune, in a repository of their own under a temporary directory. No learner
runs, and nothing is written elsewhere."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

here = Path(__file__).resolve().parent
exe = "_build/default/bin/e2.exe"
# The stand-in prints its words, so each command has an output of its own. It refuses "never".
learner = """#!/bin/sh
case "$*" in
  *never*) exit 2;;
  --*) echo "pairs $*";;
  *) D=0.5; echo "{\\"D\\": $D, \\"words\\": \\"$*\\", \\"before\\": {\\"processor_seconds\\": $$}, \\"processor_seconds\\": $$}";;
esac
"""
dune = """#!/bin/sh
shift 3
mkdir -p _build/default/bin
for exe; do
  source="${exe%.exe}.ml"
  if grep -q broken "$source"; then echo "Error: broken $source" >&2; exit 1; fi
  rm -f "_build/default/$exe" && cp "$source" "_build/default/$exe" && chmod +x "_build/default/$exe"
done
"""
found = ["16", "4", "7", "1048576", "residual-age", "parallel", "32", "visits", "pair", "0.1", "1/2", "copies=first"]
supplied = ["64", "4", "7", "4194304", "scheduled", "fixed", "32", "visits", "pair", "0.1", "1/2", "schedule=3@0,5@2097152"]
changed = ["16", "4", "7", "1048576", "residual-age", "parallel", "32", "visits", "pair", "0.1", "1/2", "change=2097152:kept"]


def sha256(data):
    return hashlib.sha256(data).hexdigest()


class Recheck(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "checkout"
        for name in ("e1-items/table.py", "e2/study.py", "e2/settings.json", "e2-grouping/check.py"):
            (self.root / "runs" / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(here / name, self.root / "runs" / name)
        tools = Path(folder.name) / "tools"
        tools.mkdir()
        (tools / "dune").write_text(dune)
        (tools / "dune").chmod(0o755)
        self.env = dict(os.environ, PATH=f"{tools}:{os.environ['PATH']}", GIT_CONFIG_GLOBAL="/dev/null", PYTHONDONTWRITEBYTECODE="1")
        self.write(".gitignore", "_build/\n")
        self.write("bin/e2.ml", learner)
        self.git("init", "-q")
        for name, words in (("found", found), ("supplied", supplied), ("changed", changed)):
            self.record(name, words)
        self.first = self.commit()

    def write(self, name, text):
        (self.root / name).parent.mkdir(parents=True, exist_ok=True)
        (self.root / name).write_text(text)

    def git(self, *words):
        done = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *words], cwd=self.root, env=self.env, check=True, capture_output=True)
        return done.stdout.decode().strip()

    def commit(self):
        self.git("add", ".")
        self.git("commit", "-qm", "state")
        return self.git("rev-parse", "HEAD")

    def record(self, name, words, **other):
        """A record as runs/e2-fresh/study.py saves it."""
        before = ["2097152"] if words is changed else []
        stream = ["--generate-change" if before else "--generate", *words[:3], *before, words[3]]
        r = dict(program=sha256(learner.encode()), command=[exe, *words], sha256=sha256(f"pairs {' '.join(stream)}\n".encode()), result=dict(D=.5))
        r.update(other)
        r["inputs"] = sha256(json.dumps([r["program"], r["command"], r["sha256"]]).encode())
        r["checksum"] = sha256(json.dumps(r["result"], sort_keys=True).encode())
        self.write(f"runs/e2-some/16-7/{name}.json", json.dumps({k: v for k, v in r.items() if v is not None}))

    def ask(self, *words):
        done = subprocess.run([sys.executable, str(here / "recheck.py"), *words], cwd=self.root, env=self.env, capture_output=True, text=True)
        self.assertEqual("SAME:" in done.stdout, done.returncode == 0, f"MISMATCH what is said and the status\n{done.stdout}{done.stderr}")
        return done.returncode, done.stdout

    def says(self, status, line, *words):
        code, text = self.ask(*words)
        self.assertEqual(code, status, f"MISMATCH status of {words}\n{text}")
        self.assertRegex(text, line, f"MISMATCH what is said of {words}")

    def test_what_runs(self):
        self.says(0, f"commit {self.first}\ntree clean\nprogram {exe} {sha256(learner.encode())}\n", "records", "e2-some")
        self.write("notes.txt", "")
        self.says(0, "TREE NOT CLEAN, 1 paths: notes.txt\n", "records", "e2-some")
        # A program that is older than its source is built again before anything is said of it.
        new = learner + "# new\n"
        self.write("bin/e2.ml", new)
        self.says(1, f"program {exe} {sha256(new.encode())}\n", "records", "e2-some")

    def refuses(self, line):
        for words in (("records", "e2-some"), ("builds", self.first)):
            self.says(2, f"NO ANSWER {line}\n", *words)

    def test_records(self):
        self.says(0, "3 records\n  3 by .*, the program built here", "records", "e2-some")
        self.record("found", found, program="f"*64)
        self.commit()
        self.says(1, "DIFFERS 1 records of e2-some by f{64}\n", "records", "e2-some")
        self.record("found", found, program=None)
        self.commit()
        self.says(2, "NO ANSWER 1 records of e2-some name no program\n", "records", "e2-some")
        self.record("found", found)
        path = self.root / "runs/e2-some/16-7/found.json"
        whole = path.read_text()
        # The saved checksums show an edit that was committed.
        for old, new in (("0.5", "0.6"), ("copies=first", "copies=both")):
            path.write_text(whole.replace(old, new))
            self.commit()
            self.says(1, "DIFFERS .*found.json was edited\n", "records", "e2-some")
        self.says(2, "NO ANSWER no record in runs/e2-other\n", "records", "e2-other")

    def test_last_commit(self):
        """A file of a study that is not as committed. An old record has no digest of its command."""
        self.record("found", found, program=None)
        self.commit()
        path = self.root / "runs/e2-some/16-7/found.json"
        whole, line = path.read_text(), "1 committed files of e2-some are changed or missing, first .*found.json"
        path.write_text(whole.replace("copies=first", "copies=both"))
        self.refuses(line)
        path.unlink()
        self.refuses(line)
        self.git("add", ".")
        self.refuses(line)
        path.write_text(whole)
        self.git("add", ".")
        # Git calls the tree clean in these two states of its index.
        self.git("sparse-checkout", "set", "--no-cone", "/*", "!found.json")
        self.assertFalse(path.exists() or self.git("status", "--porcelain"), "MISMATCH a sparse checkout")
        self.refuses(line)
        self.git("sparse-checkout", "disable")
        self.git("update-index", "--assume-unchanged", str(path))
        path.write_text(whole.replace("copies=first", "copies=both"))
        self.assertFalse(self.git("status", "--porcelain"), "MISMATCH an edit that git does not show")
        self.refuses(line)
        path.write_text(whole)
        # A new record is read before it is committed, by the same rules, staged or not.
        self.record("new", found)
        for _ in range(2):
            self.says(2, "e2-some: 4 records\n(.*\n)*NO ANSWER 1 records of e2-some name no program\n", "records", "e2-some")
            self.says(0, "\n7 kinds", "builds", self.first)
            self.git("add", ".")
        self.write("runs/e2-some/16-7/new.json", "{}")
        self.refuses(".*new.json is no record, .*")

    def test_form(self):
        """A record that breaks a rule, though it was committed."""
        path = self.root / "runs/e2-some/16-7/found.json"
        whole = json.loads(path.read_text())
        old = {k: v for k, v in whole.items() if k not in ("program", "sha256")}

        def without(record, *names):
            return {k: v for k, v in record.items() if k not in names}

        for record, line in (
                ([], "is no record"), ({}, "is no record, it lacks checksum inputs result"),
                (without(whole, "checksum", "result"), "is no record, it lacks checksum result"),
                (without(whole, "sha256"), "is no record, it lacks sha256"),
                (dict(whole, inputs=None), "is no record, it lacks inputs"),
                (dict(whole, program=None), "is no record, it lacks program"),
                (dict(whole, command=[]), "is no record, it names no command"),
                (without(old, "inputs"), "is no record, it lacks inputs"),
                (without(old, "command"), "is no record, it names no command")):
            path.write_text(json.dumps(record))
            self.commit()
            self.refuses(f".*found.json {line}")
        path.write_text(json.dumps(whole)[:-9])
        self.commit()
        self.refuses(".*found.json was cut short")

    def test_old_forms(self):
        """A command in the result, one in both places, and a stream of the first studies."""
        for own in (dict(command=None, program=None, sha256=None, result=dict(command=[exe, *found])), dict(result=dict(command=[exe, "never"]))):
            self.record("found", found, **own)
            self.commit()
            self.says(0, "\n7 kinds of command, 0 differ, 0 without an answer\n", "builds", self.first)
        stream = json.dumps(dict(command=[exe, "--generate", "16", "4", "7", "9"], sha256="0"*64))
        self.write("runs/e2/first/16-7/stream.json", stream)
        self.commit()
        self.says(2, "NO ANSWER 1 records of e2 name no program\n", "records", "e2")
        self.says(0, "\n7 kinds", "builds", self.first)
        self.write("runs/e2-some/16-7/stream.json", stream)
        self.refuses(".*stream.json is no record, it lacks checksum inputs result")

    def test_builds(self):
        self.says(0, "same byte for byte.*\n(.*\n)*7 kinds of command, 0 differ", "builds", self.first)
        # Another file that does the same. The figures of the machine differ on every run.
        self.write("bin/e2.ml", learner + "# new\n")
        self.says(0, "\n7 kinds of command, 0 differ, 0 without an answer\n", "builds", self.first)
        words = "16 4 residual-age parallel 32 visits pair 1/2"
        for old, new, status, line in (
                # A last digit, on one kind of command alone.
                ("D=0.5;", 'D=0.5; case "$*" in *copies=first) D=0.5000000000000001;; esac;', 1,
                 f"\nDIFFERS {words} copies=first\n  rounded numbers that differ: 1, .*at D 0.5.*\n  other changes: 0\n"),
                ("  --*)", '  *change=150000:kept) echo "{}";;\n  --*)', 1, f"\nDIFFERS {words} change:kept\n"),
                ("never", "schedule=3@0,5@7500", 1, "DIFFERS 64 4 scheduled .*schedule:both\n  only the old program takes it"),
                ('"pairs $*"', '"other $*"', 1, "DIFFERS --generate-change 16 4\n  another stream\n")):
            self.assertIn(old, learner)
            self.write("bin/e2.ml", learner.replace(old, new))
            self.says(status, line, "builds", self.first)
            self.says(status, line.replace("only the old", "only the new"), "builds", exe, self.first)

    def test_missing(self):
        """What is left of a study does not pass for all of it."""
        self.write("bin/e2.ml", learner.replace("  --*)", '  *copies=first) echo "{}";;\n  --*)'))
        path = self.root / "runs/e2-some/16-7/found.json"
        path.unlink()
        self.says(2, "NO ANSWER 1 committed files of e2-some are changed or missing, first .*found.json\n", "builds", self.first)
        # Nor does another study when a whole folder is gone.
        self.write("runs/e2-other/16-7/found.json", self.git("show", "HEAD:runs/e2-some/16-7/found.json"))
        shutil.rmtree(self.root / "runs/e2-some")
        self.says(2, "NO ANSWER 3 committed files of e2-some are changed or missing", "builds", self.first)

    def replay(self, study):
        done = subprocess.run([sys.executable, "runs/e2-grouping/check.py", "--replay", study], cwd=self.root, env=self.env, capture_output=True, text=True)
        return done.returncode, done.stdout, done.stderr

    def test_replay(self):
        """A replay builds and names the programs of its own study alone, and first compares its records with the last commit."""
        for name in ("recheck.py", "e2/tables.py", "e2-supplied/study.py", "e2-recovery/study.py", "e2-recovery/settings.json", "e2-climb/study.py", "e2-climb/settings.json"):
            (self.root / "runs" / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(here / name, self.root / "runs" / name)
        self.write("reference/expected.txt", (here.parent / "reference/expected.txt").read_text())
        self.write("bin/e2_recovery.ml", learner)
        other, pairs = "_build/default/bin/e2_recovery.exe", b"pairs --generate 16 4 7 9\n"
        for study, programs in (("e2-heads", (exe,)), ("e2-climb", (exe, other))):
            folder = f"runs/{study}/report/16-7"
            self.write(f"{folder}/stream.json", json.dumps(dict(command=[exe, "--generate", "16", "4", "7", "9"], sha256=sha256(pairs))))
            for program in programs:
                result = dict(D=.5, words="arm", failed=None)
                own = dict(command=[program, "arm"], checksum=sha256(json.dumps(result, sort_keys=True).encode()), result=result)
                self.write(f"{folder}/{Path(program).stem}.json", json.dumps(own))
        # The stand-in saves its process where a learner has none, and says nothing of a failure.
        plain = learner.replace(', \\"before\\": {\\"processor_seconds\\": $$}', ', \\"failed\\": null')
        for name in ("e2", "e2_recovery"):
            self.write(f"bin/{name}.ml", plain)
        self.commit()
        said = {study: self.replay(study) for study in ("e2-heads", "e2-climb")}
        for study, programs in (("e2-heads", [exe]), ("e2-climb", [exe, other])):
            code, text, error = said[study]
            self.assertEqual(code, 0, f"MISMATCH a replay of {study}\n{text}{error}")
            self.assertEqual([line.split()[1] for line in text.splitlines() if line.startswith("program ")], programs, f"MISMATCH programs of {study}")
        self.write("bin/e2_recovery.ml", "# broken\n")
        self.assertEqual([self.replay(study)[0] for study in ("e2-heads", "e2-climb")], [0, 1], "MISMATCH a build that a study does not need")
        self.write("bin/e2_recovery.ml", plain)
        for name, edited in (("e2.json", False), ("stream.json", False), ("e2.json", True)):
            path = self.root / "runs/e2-climb/report/16-7" / name
            text = path.read_text()
            path.unlink()
            if edited:
                path.write_text(text + "\n")
            code, out, error = self.replay("e2-climb")
            self.assertEqual((code, "recorded arms" in out), (1, False), "MISMATCH a replay without a committed record")
            self.assertIn(f"1 committed files of e2-climb are changed or missing, first runs/e2-climb/report/16-7/{name}", error, "MISMATCH the missing record")
            path.write_text(text)

    def test_which_builds(self):
        """A program file is compared as it was when the comparison began, though this checkout then
        builds another in its place. A file named without a folder is not looked up elsewhere."""
        self.says(0, "tree clean", "records", "e2-some")
        shutil.copy(self.root / exe, self.root / "true")
        self.write("bin/e2.ml", learner.replace("D=0.5", "D=0.6"))
        for old in (exe, "true"):
            self.says(1, ", 3 differ, 0 without", "builds", old)

    def test_kinds(self):
        """Items that are there from the start are a kind of their own, whichever record comes first."""
        for name, entries in (("later", "3@9,5@2097152"), ("start", "3@0,5@0")):
            self.record(name, [*supplied[:-1], f"schedule={entries}"])
        self.write("bin/e2.ml", learner.replace("  --*)", '  *schedule=3@0,5@0) echo "{}";;\n  --*)'))
        self.says(1, ", 1 differ, .*\n(.*\n)*DIFFERS 64 4 .*schedule:start\n", "builds", self.first)

    def test_no_answer(self):
        self.write("bin/e2.ml", learner + "# new\n")
        self.record("found", [*found, "never"])
        self.commit()
        for old in (self.first, exe):
            self.says(2, "NO ANSWER .* never: neither program takes it\n", "builds", old)
        # A stream that one program cannot make comes from the other, and without one nothing runs.
        self.record("found", found)
        self.commit()
        for program, status, line in ((learner, 1, "DIFFERS --generate 16 4\n"), (learner + "# new\n", 1, "DIFFERS --generate 16 4\n")):
            self.write("bin/e2.ml", program.replace("  --*", "  --generate\\ *) exit 2;;\n  --*"))
            self.says(status, line, "builds", self.first)
            self.says(status, line, "builds", exe, self.first)
            shutil.copy(self.root / exe, self.root / "mute")
        self.write("bin/e2.ml", (self.root / "mute").read_text() + "# other\n")
        self.says(2, "NO ANSWER .*copies=first: neither program makes its stream\n", "builds", "mute")
        self.write("bin/e2.ml", learner + "# new\n")
        self.record("found", ["8", *found[1:]])
        self.commit()
        self.says(2, "NO ANSWER unknown command in .*found.json: .*e2.exe 8 4 7 ", "builds", self.first)
        self.says(2, "NO ANSWER git .*nowhere", "builds", "nowhere")
        self.write("bin/e2.ml", learner + "# broken\n")
        for words in (("records", "e2-some"), ("builds", self.first)):
            self.says(2, "NO ANSWER dune build .* Error: broken", *words)
        broken = self.commit()
        self.write("bin/e2.ml", learner)
        self.says(2, "NO ANSWER dune build .* Error: broken", "builds", broken)


if __name__ == "__main__":
    unittest.main()
