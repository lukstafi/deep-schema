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
  *) echo "{\\"D\\": 0.5, \\"words\\": \\"$*\\", \\"before\\": {\\"processor_seconds\\": $$}, \\"processor_seconds\\": $$}";;
esac
"""
dune = """#!/bin/sh
if grep -q broken bin/e2.ml; then echo "Error: broken" >&2; exit 1; fi
mkdir -p _build/default/bin && rm -f _build/default/bin/e2.exe && cp bin/e2.ml _build/default/bin/e2.exe && chmod +x _build/default/bin/e2.exe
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
        self.write("bin/e2.ml", learner + "# new\n")
        self.says(1, f"program {exe} {sha256((learner + '# new\n').encode())}\n", "records", "e2-some")

    def test_records(self):
        self.says(0, "3 records\n  3 by .*, the program built here", "records", "e2-some")
        self.says(0, "3 streams NOT made again", "records", "e2-some")
        self.says(0, "3 streams made again", "records", "e2-some", "--streams")
        self.record("found", found, program="f"*64)
        self.says(1, "DIFFERS 1 records of e2-some by f{64}\n", "records", "e2-some")
        self.record("found", found, program=None)
        self.says(2, "NO ANSWER 1 records of e2-some name no program\n", "records", "e2-some")
        self.record("found", found, sha256="0"*64)
        self.says(1, "DIFFERS .*found.json has another stream\n", "records", "e2-some", "--streams")
        path = self.root / "runs/e2-some/16-7/found.json"
        self.record("found", found)
        whole = path.read_text()
        for old, new in (("0.5", "0.6"), ("copies=first", "copies=both")):
            path.write_text(whole.replace(old, new))
            self.says(1, "DIFFERS .*found.json was edited\n", "records", "e2-some")
        path.write_text(whole[:-9])
        self.says(2, "NO ANSWER .*found.json was cut short\n", "records", "e2-some")
        path.unlink()
        self.says(2, "NO ANSWER 1 committed files of e2-some are missing", "records", "e2-some")
        self.git("add", ".")
        self.says(2, "NO ANSWER 1 committed files of e2-some are missing", "records", "e2-some")
        self.says(2, "NO ANSWER no record in runs/e2-other\n", "records", "e2-other")

    def test_builds(self):
        self.says(0, "same byte for byte", "builds", self.first)
        # Another file that does the same. The figures of the machine differ on every run.
        self.write("bin/e2.ml", learner + "# new\n")
        self.says(0, "\n7 kinds of command, 0 differ, 0 without an answer\n", "builds", self.first)
        words = "16 4 residual-age parallel 32 visits pair 1/2"
        for old, new, status, line in (
                # A last digit, on one kind of command alone.
                ("  --*)", '  *copies=first) echo "{\\"D\\": 0.5000000000000001}";;\n  --*)', 1, f"\nDIFFERS {words} copies=first\n"),
                ("  --*)", '  *change=150000:kept) echo "{}";;\n  --*)', 1, f"\nDIFFERS {words} change:kept\n"),
                ("never", "schedule=3@0,5@7500", 1, "DIFFERS 64 4 scheduled .*schedule:both\n  only the old program takes it"),
                ('"pairs $*"', '"other $*"', 1, "DIFFERS --generate-change 16 4\n  another stream\n")):
            self.assertIn(old, learner)
            self.write("bin/e2.ml", learner.replace(old, new))
            self.says(status, line, "builds", self.first)
            self.says(status, line.replace("only the old", "only the new"), "builds", exe, self.first)

    def test_which_builds(self):
        """A program file is compared as it was when the comparison began, though this checkout then
        builds another in its place. A file named without a folder is not looked up elsewhere."""
        self.says(0, "tree clean", "records", "e2-some")
        shutil.copy(self.root / exe, self.root / "true")
        self.write("bin/e2.ml", learner.replace("0.5", "0.6"))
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
        self.says(2, "NO ANSWER .* never: neither program takes it\n", "builds", self.first)
        # A stream that one program cannot make comes from the other, and without one nothing runs.
        self.record("found", found)
        for program, status, line in ((learner, 1, "DIFFERS --generate 16 4\n"), (learner + "# new\n", 1, "DIFFERS --generate 16 4\n")):
            self.write("bin/e2.ml", program.replace("  --*", "  --generate\\ *) exit 2;;\n  --*"))
            self.says(status, line, "builds", self.first)
            self.says(status, line, "builds", exe, self.first)
            shutil.copy(self.root / exe, self.root / "mute")
        self.write("bin/e2.ml", (self.root / "mute").read_text() + "# other\n")
        self.says(2, "NO ANSWER .*copies=first: neither program makes its stream\n", "builds", "mute")
        self.write("bin/e2.ml", learner + "# new\n")
        self.record("found", ["8", *found[1:]])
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
