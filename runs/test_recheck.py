"""Plant a difference for each question that recheck.py answers. A shell script stands in for the
learner and another for dune, in a repository of their own under a temporary directory. No learner
runs, and nothing is written elsewhere."""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest

here = Path(__file__).resolve().parent
exe = "_build/default/bin/e2.exe"
# The stand-in prints its words, so each command has an output of its own. It refuses "never". Its
# streams repeat the group and the seed, whose digits, spaces and line ends are pairs of any size.
learner = """#!/bin/sh
D=0.5
case "$*" in
  *never*) exit 2;;
  --generate\\ *) yes "$3 $4" | head -c $(($5 + 1));;
  --generate-change*) yes "$3 $4" | head -c $(($5 + $6 + 2));;
  --places*) echo "[1, 0, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15]";;
  *) echo "{\\"D\\": $D, \\"words\\": \\"$*\\", \\"stream_digest\\": \\"$(openssl md5 -r | cut -c1-32)\\", \\"failed\\": null, \\"blocks\\": [[1]], \\"before\\": {\\"processor_seconds\\": $$}, \\"processor_seconds\\": $$}";;
esac
"""


def planted(case, program=learner):
    """The stand-in with a case of its own before all others."""
    return program.replace("  *never*)", f"  {case};;\n  *never*)")


def moved(words, error=.6, program=learner):
    """The stand-in with another error on the commands that these words match."""
    return program.replace("D=0.5\n", f'D=0.5\ncase "$*" in {words}) D={error};; esac\n')


def stream(group, seed, count):
    """The first pulls that the stand-in makes."""
    return (f"{group} {seed}\n"*count).encode()[:count]


dune = """#!/bin/sh
shift 3
land="$LAND-${PWD##*/}"
if [ -f "$land" ]; then sh "$land"; fi
mkdir -p _build/default/bin
for exe; do
  source="${exe%.exe}.ml"
  if grep -q broken "$source"; then echo "Error: broken $source" >&2; exit 1; fi
  rm -f "_build/default/$exe" && cp "$source" "_build/default/$exe" && chmod +x "_build/default/$exe"
done
"""
# A study with one choice between two arms, and a table of their errors and lengths.
rebuild = """import csv, json, sys
from pathlib import Path
def run():
    root, runs = Path("runs/e2-pick"), {}
    for arm in ("a", "b"):
        record = json.loads((root / f"trial/16-7/{arm}.json").read_text())
        if record["command"][-1] != arm: raise ValueError("MISMATCH command")
        runs[arm] = record["result"]
    winner = min(runs, key=lambda arm: runs[arm]["D"])
    (root / "choice.json").write_text(json.dumps(dict(code=sys.argv[0], winner=winner, step=runs[winner]["step"], best=runs[winner]["D"])))
    if runs["b"]["at"] == 7: (root / "more.csv").write_text("a\\n")
    if runs["a"]["at"] < 0: raise ValueError("MISMATCH a run that has no arrival")
    with (root / "table.csv").open("w") as f: csv.writer(f).writerows([("arm", "D", "at", "pair", "seconds"), *((a, r["D"], r["at"], f"8={r['D']}", r["processor_seconds"]) for a, r in runs.items())])
studies, no_arm, left_out = {"e2-pick": run}, {"e2-pick": ("count.csv",)}, {"e2-some": "it is a stand-in"}
if __name__ == "__main__": studies[sys.argv[1]]()
"""
found = ["16", "4", "7", "1048576", "residual-age", "parallel", "32", "visits", "pair", "0.1", "1/2", "copies=first"]
supplied = ["64", "4", "7", "4194304", "scheduled", "fixed", "32", "visits", "pair", "0.1", "1/2", "schedule=3@0,5@2097152"]
changed = ["16", "4", "7", "1048576", "residual-age", "parallel", "32", "visits", "pair", "0.1", "1/2", "change=2097152:kept"]


def sha256(data):
    return hashlib.sha256(data).hexdigest()


class Conclusions(unittest.TestCase):
    def test_studies(self):
        """Plants in the recorded results of three real studies. A last digit, a rule that loses the
        choice, an arrival that moves the figures of a choice but not
        the choice, and a study that has none."""
        sys.path.insert(0, str(here))
        import recheck
        commit = recheck.head()

        def error(result, change):
            result["selection"] *= change
            result["final"][1] *= change

        def arrival(result, change):
            result["fine"] = int(change*result["fine"])

        with tempfile.TemporaryDirectory() as folder:
            for name, study, stem, plant, change, stands, flips in (
                    ("digit", "e2-heads", "found-restart", error, 1 + 2**-50, True, False),
                    ("flip", "e2-heads", "found-restart", error, 3, False, True),
                    ("figure", "e2-copies", "first-half", arrival, .5, True, False),
                    ("tables", "e2-reach", "q2-residual-age-parallel-visits-pair-0.1", error, 1 + 2**-50, False, False)):
                own, planted = Path(folder) / name, 0
                for path, data in recheck.contents(recheck.committed(study, commit)):
                    if path.name != "stream.json":
                        record = json.loads(data)
                        if path.parts[2] in ("choose", "trial", "20031") and path.stem == stem:
                            plant(record["result"], change)
                            planted += 1
                        there = own / path.relative_to("runs")
                        there.parent.mkdir(parents=True, exist_ok=True)
                        there.write_text(json.dumps(record))
                (own / "replay.json").write_text('{"programs": {}}')
                text = io.StringIO()
                with self.subTest(name), contextlib.redirect_stdout(text):
                    wrong, unknown = recheck.conclusions(study, [own], commit)
                    said = f"{text.getvalue()}{unknown}"
                    self.assertIn(f"arms replaced, {planted} of them by another result", said, "MISMATCH the planted results")
                    self.assertGreater(planted, 0, "MISMATCH nothing planted")
                    self.assertEqual("EVERY CHOICE AND VERDICT STANDS" in said, stands, f"MISMATCH {name} in {study}\n{said}")
                    self.assertEqual(any("choices" in line for line in wrong), flips, f"MISMATCH {name} in {study}\n{said}")
                    self.assertEqual("saved no choice or verdict, so only its tables" in said, name == "tables", f"MISMATCH {name} in {study}\n{said}")
                    if name == "figure":
                        self.assertEqual((any("beside" in line for line in wrong), unknown), (True, []), f"MISMATCH {name} in {study}\n{said}")

    def test_streams(self):
        """The two studies that make their streams again refuse a program that makes others."""
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "clone"
            subprocess.run(["git", "clone", "-q", "--shared", str(here.parent), str(root)], check=True)
            shutil.copy(here / "rebuild.py", root / "runs")
            own = root / exe
            own.parent.mkdir(parents=True)
            own.write_text("#!/bin/sh\necho another\n")
            own.chmod(0o755)
            for study in ("e2-clock", "e2-grouping"):
                done = subprocess.run([sys.executable, "-B", "runs/rebuild.py", study], cwd=root, capture_output=True, text=True)
                self.assertIn("MISMATCH the program makes another stream", done.stderr, f"MISMATCH the streams of {study}")

    def test_refused(self):
        """A result that a study's own runner refuses stops the rebuild too."""
        def failed(result):
            result.update(failed=1, blocks=[])

        def samples(result):
            result["blocks"][0]["samples"] += 1

        def window(result):
            result["selection_samples"] += 1

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "clone"
            subprocess.run(["git", "clone", "-q", "--shared", str(here.parent), str(root)], check=True)
            shutil.copy(here / "rebuild.py", root / "runs")
            for study, arm, plant, message in (
                    ("e2-recovery", "choose/20031/plain.json", failed, "incomplete comparison"), ("e2-recovery", "choose/20031/pair.json", failed, "incomplete comparison"),
                    ("e2-recovery", "report/*/key.json", samples, "scoring"), ("e2-climb", "choose/64-20031/fit-0-true.json", samples, "scoring"),
                    ("e2-supplied", "choose/16-20031/*.json", samples, "scoring"), ("e2-reach", "20031/q2-residual-age-*.json", window, "selection window"),
                    ("e2/confirmation", "16-4-*/q1-supplied-*.json", window, "selection window")):
                path = next(p for p in sorted((root / "runs" / study).glob(arm)) if p.name != "stream.json")
                old = path.read_text()
                record = json.loads(old)
                plant(record["result"])
                path.write_text(json.dumps(record))
                done = subprocess.run([sys.executable, "-B", "runs/rebuild.py", study], cwd=root, capture_output=True, text=True)
                self.assertIn(f"ValueError: MISMATCH {message}\n", done.stderr, f"MISMATCH accepted {path.relative_to(root)}")
                path.write_text(old)

    def test_series(self):
        """The series of e2-copies reads the committed choice, and the trial's own one is left to compare."""
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            own = root / "runs/e2-copies"
            own.mkdir(parents=True)
            shutil.copy(here / "rebuild.py", root / "runs")
            (own / "selection.json").write_text("committed")
            (own / "tables.py").write_text("""import sys
from pathlib import Path
choice = Path("runs/e2-copies/selection.json")
if sys.argv[2] == "trial": choice.write_text("of the replay")
else: Path("runs/e2-copies/read").write_text(choice.read_text())
""")
            for words in (["init", "-q"], ["add", "."], ["-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "t"]):
                subprocess.run(["git", *words], cwd=root, check=True)
            subprocess.run([sys.executable, "-B", "runs/rebuild.py", "e2-copies"], cwd=root, check=True)
            self.assertEqual(((own / "read").read_text(), (own / "selection.json").read_text()), ("committed", "of the replay"), "MISMATCH the choice of the series")

    def test_names(self):
        """Every study of the workshop is covered or left out with a reason, and none is both."""
        known = runpy.run_path(str(here / "rebuild.py"))
        covered, out = set(known["studies"]), known["left_out"]
        self.assertEqual(covered & out.keys(), set(), "MISMATCH a study that is covered and left out")
        self.assertEqual(covered | out.keys(), {"e2/confirmation", *(p.name for p in here.glob("e2*") if p.is_dir())},
                         "MISMATCH the studies that runs/rebuild.py names in studies or left_out")
        self.assertTrue(all(out.values()), "MISMATCH a study that is left out without a reason")

    def test_command(self):
        """A study that asks for another command than the recorded one gets no result."""
        rebuild = runpy.run_path(str(here / "rebuild.py"))
        path = next((here / "e2-heads/report").glob("*/found-restart.json"))
        command = json.loads(path.read_text())["command"]
        self.assertTrue(rebuild["saved"](path, command), "MISMATCH the recorded command")
        with self.assertRaisesRegex(ValueError, "another command", msg="MISMATCH accepted another command"):
            rebuild["saved"](path, [*command, "after=20"])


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
        self.env = dict(os.environ, PATH=f"{tools}:{os.environ['PATH']}", GIT_CONFIG_GLOBAL="/dev/null", PYTHONDONTWRITEBYTECODE="1",
                        LAND=str(self.root / ".git/land"))
        self.write(".gitignore", "_build/\n")
        self.write("runs/rebuild.py", rebuild)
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
        r = dict(program=sha256(learner.encode()), command=[exe, *words], sha256=sha256(b"stream"), result=dict(D=.5))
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
        self.says(0, f"commit {self.first}\ntree clean\nprogram {exe} {sha256(learner.encode())}\nrecords of commit {self.first}, not of the disk\n", "records", "e2-some")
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
        self.says(2, "NO ANSWER no record in runs/e2-other of commit .*\n", "records", "e2-other")

    def disks(self, path):
        """Bring the disk into states where a search of it misses or misreads a committed record."""
        whole, aside = path.read_text(), self.root.parent / "aside"
        path.unlink()
        yield "a record that is gone"
        path.write_text("{}")
        yield "an edited record"
        self.git("update-index", "--assume-unchanged", str(path))
        yield "an edited record that git does not show"
        self.git("update-index", "--no-assume-unchanged", str(path))
        path.write_text(whole)
        self.git("add", str(path))
        self.git("sparse-checkout", "set", "--no-cone", "/*", f"!{path.name}")
        self.assertFalse(path.exists(), "MISMATCH a sparse checkout")
        yield "a sparse checkout"
        self.git("sparse-checkout", "disable")
        for folder in (path.parent, path.parent.parent):
            folder.rename(aside)
            yield f"no folder {folder.name}"
            folder.symlink_to(aside)
            yield f"a link in place of the folder {folder.name}"
            folder.unlink()
            aside.rename(folder)
        path.parent.chmod(0o311)
        yield "a folder that cannot be listed"
        path.parent.chmod(0o755)
        path.rename(path.with_suffix(".JSON"))
        yield "a name in capitals"
        path.with_suffix(".JSON").rename(path)

    def test_last_commit(self):
        """Every committed record counts, and no other."""
        self.write("bin/e2.ml", moved("*copies=first"))
        for state in self.disks(self.root / "runs/e2-some/16-7/found.json"):
            with self.subTest(state):
                self.says(1, "e2-some: 3 records\n", "records", "e2-some")
                self.says(1, "\n7 kinds of command, 1 differ, .*\n(.*\n)*DIFFERS 16 4 .*copies=first\n", "builds", self.first)
        self.write("bin/e2.ml", learner)
        self.record("new", [*found[:-1], "copies=both"])
        for records, commands in ((3, 7), (3, 7), (4, 8)):
            self.says(0, f"e2-some: {records} records\n", "records", "e2-some")
            self.says(0, f"\n{commands} kinds", "builds", self.first)
            # The new record is staged after the first round and committed after the second.
            self.commit() if self.git("diff", "--cached", "--name-only") else self.git("add", ".")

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
        blob = self.git("rev-parse", "HEAD:runs/e2-some/16-7/found.json")
        (self.root / ".git/objects" / blob[:2] / blob[2:]).unlink()
        self.refuses("git cannot read .*found.json as it was committed")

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
        self.commit()
        self.refuses(".*stream.json is no record, it lacks checksum inputs result")

    def test_builds(self):
        self.says(0, "same byte for byte.*\n(.*\n)*7 kinds of command, 0 differ", "builds", self.first)
        # Another file that does the same. The figures of the machine differ on every run.
        self.write("bin/e2.ml", learner + "# new\n")
        self.says(0, "\n7 kinds of command, 0 differ, 0 without an answer\n", "builds", self.first)
        words = "16 4 residual-age parallel 32 visits pair 1/2"
        for new, status, line in (
                # A last digit, on one kind of command alone.
                (moved("*copies=first", .5000000000000001), 1,
                 f"\nDIFFERS {words} copies=first\n  rounded numbers that differ: 1, .*at D 0.5.*\n  other changes: 0\n"),
                (moved("*change=150000:kept"), 1, f"\nDIFFERS {words} change:kept\n"),
                (planted("*schedule=3@0,5@7500) exit 2"), 1, "DIFFERS 64 4 scheduled .*schedule:both\n  only the old program takes it"),
                (planted("--places*) echo [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15]"), 1, "DIFFERS --places 16 4\n  another stream\n"),
                (planted("--generate-change*) yes 5 | head -c 300002"), 1, "DIFFERS --generate-change 16 4\n  another stream\n")):
            self.assertNotEqual(new, learner)
            self.write("bin/e2.ml", new)
            self.says(status, line, "builds", self.first)
            self.says(status, line.replace("only the old", "only the new"), "builds", exe, self.first)

    def test_forms(self):
        """What counts as an output, by the kind of command, and what is refused though it could be read."""
        sys.path.insert(0, str(here))
        import recheck
        arm, data = [exe, *found], stream(4, 7, 9)
        good = dict(stream_digest=hashlib.md5(data).hexdigest(), failed=None, blocks=[[1]], D=.5)
        said = lambda **own: json.dumps({**good, **own}).encode()
        less = lambda name: json.dumps({k: v for k, v in good.items() if k != name}).encode()
        makes, changes, wide, places = ([exe, *words.split()] for words in (
            "--generate 16 4 7 8", "--generate-change 16 4 7 3 4", "--generate 256 4 7 1", "--places 16 4 7"))
        order = json.dumps([1, 0, *range(2, 16)]).encode()
        units = [exe, "--supplied", "16", "7", "8", "plain", "0.1"]
        for command, printed in ((arm, said()), (arm, said(failed=7, blocks=[])), (arm, said(failed=7)), (arm, said(blocks=[[0, .5], [8, .25]])),
                                 (units, said(blocks=[dict(steps=4), dict(steps=8)])),
                                 (makes, data), (makes, bytes([63]*9)), (changes, data), (wide, b"\xff\3\0\0"), (places, order)):
            recheck.read(command, printed, data)
        for command, printed, says in (
                (arm, b"", "Expecting value"), (arm, said()[:-9], "."), (arm, said() + b"done", "Extra data"), (arm, b"\xff", "."),
                (arm, b"{}", "does not name the stream"), (arm, b"[]", "no object"), (arm, b"null", "no object"),
                (arm, said(stream_digest=hashlib.md5(b"").hexdigest()), "does not name the stream"),
                (arm, less("failed"), "whether the learner failed"), (arm, said(failed=False), "whether the learner failed"),
                (arm, less("blocks"), "no blocks"), (arm, said(blocks=[]), "no blocks"), (arm, said(failed=7, blocks={}), "no blocks"),
                (arm, said(failed=-1), "whether the learner failed"), (arm, said(failed=9), "whether the learner failed"),
                *((own, said(blocks=blocks), "without a step of its own") for own in (arm, units) for blocks in (
                    [None], [[]], [{}], [[.5]], [[True]], [[-1]], [[9]], [[4], [4]], [[4], [2]], [dict(steps=9)], [dict(steps=None)])),
                (arm, said(D=float("nan")), "the number NaN"), (arm, said(D=float("-inf")), "the number -Infinity"), (arm, said().replace(b"0.5", b"1e999"), "the number 1e999"),
                (arm, said()[:-1] + b', "D": 0.5}', "a repeated name"), (arm, said(before={}).replace(b"{}", b'{"D": 1, "D": 2}'), "a repeated name"),
                (makes, b"", "no stream"), (makes, data[:-1], "no stream"), (makes, data + b"\0", "no stream"), (makes, bytes([64]*9), "no stream"),
                (changes, data[:-1], "no stream"), (wide, b"\0\4\0\0", "no stream"), (wide, b"\0\0", "no stream"),
                (places, b"[]", "each drawer once"), (places, order.replace(b"15", b"14"), "each drawer once"), (places, order.replace(b"15", b"15.0"), "each drawer once"),
                (places, order.replace(b"15", b"16"), "each drawer once"), (places, b"{}", "each drawer once"), (places, b"pairs", "Expecting value")):
            with self.assertRaisesRegex(ValueError, says, msg=f"MISMATCH accepted {printed[:200]} of {command[1:]}"):
                recheck.read(command, printed, data)

    def test_broken(self):
        """Two programs that print the same, which is no result. Every other kind still has its answer."""
        for case, count, line in (
                ('*copies=first) echo "{}"', 1, "16 4 .* copies=first: the old program printed no result: it does not name the stream that it was given"),
                ("--places*) echo", 1, "--places 16 4: the old program printed no result: Expecting value.*"),
                # Without its stream no arm of this size has an answer either.
                ("--generate\\ 16*) echo", 2, "--generate 16 4: the old program printed no result: it is no stream of this size and length")):
            broken = planted(case)
            self.assertNotEqual(broken, learner)
            self.write("bin/e2.ml", broken)
            self.ask("records", "e2-some")
            shutil.copy(self.root / exe, self.root / "broken")
            for more in ("", "# new\n"):
                self.write("bin/e2.ml", broken + more)
                self.says(2, f"\n7 kinds of command, 0 differ, {count} without an answer\n(.*\n)*NO ANSWER {line}\n", "builds", "broken")
        # Beside a program whose stream is good, the arms have an answer.
        self.write("bin/e2.ml", learner)
        self.says(2, f"\n7 kinds of command, 0 differ, 1 without an answer\nNO ANSWER {line}\n", "builds", "broken")
        self.write("bin/e2.ml", planted('*copies=first) echo "{}"'))
        self.says(2, "\nNO ANSWER .* copies=first: the new program printed no result: ", "builds", self.first)

    def test_one_command(self):
        """What the tool cannot do with one command takes no answer from another."""
        change = "DIFFERS 16 4 .*change:kept\n  rounded numbers that differ: 1, "
        # The results differ, though the size of the difference is no number.
        self.write("bin/e2.ml", moved("*change=150000:kept", program=moved("*copies=first", 10**400)))
        self.says(1, f"{change}(.*\n)*DIFFERS 16 4 .*copies=first\n  the results differ, but not how far: OverflowError.*\n(.*\n)*7 kinds of command, 2 differ, 0 without", "builds", self.first)
        # Nested deeper than Python follows, on both sides. Which step gives up depends on its version.
        deep = moved("*copies=first", "'" + '{"x": '*2000 + "0" + "}"*2000 + "'")
        self.write("bin/e2.ml", deep)
        self.ask("records", "e2-some")
        shutil.copy(self.root / exe, self.root / "deep")
        self.write("bin/e2.ml", moved("*change=150000:kept", program=deep))
        self.says(1, f"{change}(.*\n)*7 kinds of command, 1 differ, 1 without an answer\n(.*\n)*NO ANSWER 16 4 .*copies=first: RecursionError", "builds", "deep")

    def land(self, name, build="checkout", commit=True):
        """Add a file, and commit it or not, when dune next builds in the folder of this name. That is
        the checkout, or old or new for a build of a commit."""
        lines = [f'rm "$LAND-{build}"', f"cd '{self.root}'", *([f"git add {name}", "git -c user.name=t -c user.email=t@t commit -qm landed"] if commit else [f"echo >> {name}"])]
        (self.root / f".git/land-{build}").write_text("\n".join(lines) + "\n")

    def test_moved(self):
        """A commit that lands before the tool speaks leaves no answer. One that lands later changes
        nothing, since the records are those of the commit that was named."""
        def landed(name, status, line, *words, **when):
            before = self.git("rev-parse", "HEAD")
            self.land(name, **when)
            self.says(status, line.format(before), *words)
            self.assertNotEqual(self.git("rev-parse", "HEAD"), before, "MISMATCH nothing landed")

        again = "^NO ANSWER another commit landed after {}, so run this again\n$"
        self.record("both", [*found[:-1], "copies=both"])
        landed("runs/e2-some/16-7/both.json", 2, again, "records", "e2-some")
        self.says(0, "tree clean\n(.*\n)*e2-some: 4 records\n", "records", "e2-some")
        self.write("bin/e2.ml", learner + "# new\n")
        landed("bin/e2.ml", 2, "\n" + again[1:], "builds", self.first, build="old")
        self.record("last", [*found[:-1], "copies=last"])
        landed("runs/e2-some/16-7/last.json", 0, "records of commit {}, not of the disk\n(.*\n)*8 kinds", "builds", self.first, "HEAD", build="new")
        self.says(0, "\n9 kinds", "builds", self.first)
        # An edit during the build is seen, since the tree is looked at afterwards.
        self.land("notes.txt", commit=False)
        self.says(1, "TREE NOT CLEAN, 1 paths: notes.txt\n", "records", "e2-some")

    def keep(self, name, study="e2-pick", program="p", **changes):
        """What a replay with --keep leaves: the recorded results on another machine, but for changes."""
        folder = self.root.parent / name
        for path in sorted((self.root / "runs" / study).glob("*/*/*.json")):
            own = changes.get(path.stem, {})
            if path.stem != "stream" and own is not None:
                record = json.loads(path.read_text())
                result = record["result"] | dict(processor_seconds=99) | {k: v for k, v in own.items() if k != "command"}
                there = folder / path.relative_to(self.root / "runs")
                there.parent.mkdir(parents=True, exist_ok=True)
                there.write_text(json.dumps(dict(command=own.get("command", record["command"]), result=result)))
        (folder / "replay.json").write_text(json.dumps(dict(programs={exe: program})))
        return str(folder)

    def pick(self):
        """Commit a study of two arms and the tables that its records give."""
        for arm, error in (("a", .25), ("b", .5)):
            result = dict(D=error, at=1000, step=.1, stream_digest="d", processor_seconds=1)
            own = dict(command=[exe, *found[:-1], arm], inputs="i", checksum=sha256(json.dumps({k: v for k, v in result.items() if k != "processor_seconds"}, sort_keys=True).encode()), result=result)
            self.write(f"runs/e2-pick/trial/16-7/{arm}.json", json.dumps(own))
        subprocess.run([sys.executable, "runs/rebuild.py", "e2-pick"], cwd=self.root, check=True)
        self.write("runs/e2-pick/count.csv", "pulls\n5\n")
        self.commit()

    def test_conclusions(self):
        """Last digits, a figure, an arrival, a choice that flips, and what leaves no answer."""
        self.pick()
        self.says(0, "not compared: count.csv, .*\n(.*\n)*SAME: every choice, table and verdict stands as committed\n", "conclusions", "e2-pick")
        stands, digit = "\n  EVERY CHOICE AND VERDICT STANDS in choice.json\n", .25*(1 + 2**-50)
        for name, changes, status, lines, whole in (
                ("same", {}, 0, "2 of 2 arms replaced, 0 of them by another result\n(.*\n)* .* of their size: 0\n", True),
                ("digit", dict(a=dict(D=digit)), 0, "2 of 2 arms replaced, 1 of them by another result\n(.*\n)* .* of their size: 3, the largest by 8.9e-16\n", True),
                ("figure", dict(b=dict(D=.51)), 1, "entries of tables that changed: 2\n    table.csv lines\\[3\\].D 0.5 -> 0.51\n    table.csv lines\\[3\\].pair\\[1\\] 0.5 -> 0.51\n", True),
                ("arrival", dict(b=dict(at=2000)), 1, "entries of tables that changed: 1\n    table.csv lines\\[3\\].at 1000 -> 2000\n", True),
                ("number", dict(a=dict(D=.26)), 1, "other numbers beside a choice or verdict that changed: 1\n    choice.json best 0.25 -> 0.26\n", True),
                ("flip", dict(b=dict(D=.125)), 1, "choices or verdicts that changed: 1\n    choice.json winner a -> b\n", False),
                ("step", dict(a=dict(step=.3)), 1, "choices or verdicts that changed: 1\n    choice.json step 0.1 -> 0.3\n", False),
                ("more", dict(b=dict(at=7)), 1, "NO ANSWER e2-pick wrote more.csv, which is not in the commit\n", False),
                ("piece", dict(b=None), 2, "1 of 2 arms replaced, .*\n(.*\n)*NO ANSWER 1 arms of e2-pick have no result there", False),
                # A difference that was found wins over an answer that is missing.
                ("mixed piece", dict(a=dict(D=.26), b=None), 1, "best 0.25 -> 0.26\n(.*\n)*DIFFERS (.*\n)*NO ANSWER 1 arms of e2-pick have no result there", False),
                ("mixed stop", dict(a=dict(at=-1), b=dict(D=.125)), 1, "winner a -> b\n(.*\n)*DIFFERS (.*\n)*NO ANSWER e2-pick stopped", False),
                ("command", dict(b=dict(command=[exe, "c"])), 2, "NO ANSWER .*b.json had another command or stream", False),
                ("stream", dict(b=dict(stream_digest="e")), 2, "NO ANSWER .*b.json had another command or stream", False),
                ("stopped", dict(a=dict(at=-1)), 2, "NO ANSWER e2-pick stopped: ValueError: MISMATCH a run that has no arrival\nNO ANSWER e2-pick did not write table.csv\n", False)):
            with self.subTest(name):
                code, text = self.ask("conclusions", "e2-pick", "--from", self.keep(name, **changes))
                self.assertEqual((code, stands.replace("\\", "") in text), (status, whole), f"MISMATCH conclusions with {name}\n{text}")
                self.assertRegex(text, lines, f"MISMATCH what is said of {name}")
        # Two pieces make a whole, and one arm cannot come twice.
        one, two = self.keep("one", a=None), self.keep("two", b=None)
        self.says(0, "2 of 2 arms replaced", "conclusions", "e2-pick", "--from", one, two)
        self.says(2, "NO ANSWER .*belongs to no arm, or to one that another replay has too", "conclusions", "e2-pick", "--from", one, self.root.parent / "same")
        other = self.keep("other", program="q", b=None)
        self.says(2, "NO ANSWER .*other ran another .*e2.exe than the replay before it", "conclusions", "e2-pick", "--from", one, other)
        Path(two, "replay.json").rename(Path(two, "unfinished.json"))
        self.says(2, "NO ANSWER .*two holds no whole replay", "conclusions", "e2-pick", "--from", one, two)
        self.says(2, "NO ANSWER .*nowhere holds no whole replay", "conclusions", "e2-pick", "--from", "nowhere")
        self.says(2, "NO ANSWER conclusions leaves out e2-some, since it is a stand-in\n", "conclusions", "e2-some")
        self.says(2, "NO ANSWER runs/rebuild.py does not name e2-new. conclusions covers e2-pick, and leaves out e2-some\n", "conclusions", "e2-new")
        # A study whose own records give other tables cannot be judged by a replay.
        path = self.root / "runs/e2-pick/table.csv"
        path.write_text(path.read_text().replace("b,0.5", "b,0.6"))
        self.commit()
        self.says(1, "table.csv lines\\[3\\].D 0.6 -> 0.5\n", "conclusions", "e2-pick")
        self.says(2, "NO ANSWER e2-pick does not give its committed tables from its own records", "conclusions", "e2-pick", "--from", self.root.parent / "same")

    def replay(self, study, *words):
        done = subprocess.run([sys.executable, "runs/e2-grouping/check.py", "--replay", study, *words], cwd=self.root, env=self.env, capture_output=True, text=True)
        return done.returncode, done.stdout, done.stderr

    def test_replay(self):
        """A replay builds and names the programs of its own study alone, and takes the records of the last commit."""
        for name in ("recheck.py", "e2/tables.py", "e2-supplied/study.py", "e2-recovery/study.py", "e2-recovery/settings.json", "e2-climb/study.py", "e2-climb/settings.json"):
            (self.root / "runs" / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(here / name, self.root / "runs" / name)
        self.write("reference/expected.txt", (here.parent / "reference/expected.txt").read_text())
        self.write("bin/e2_recovery.ml", learner)
        other, pairs = "_build/default/bin/e2_recovery.exe", stream(4, 7, 10)
        for study, programs in (("e2-heads", (exe,)), ("e2-climb", (exe, other))):
            folder = f"runs/{study}/report/16-7"
            self.write(f"{folder}/stream.json", json.dumps(dict(command=[exe, "--generate", "16", "4", "7", "9"], sha256=sha256(pairs))))
            for program in programs:
                result = dict(D=.5, words="arm", stream_digest=hashlib.md5(pairs).hexdigest(), failed=None, blocks=[[1]], before=None)
                own = dict(command=[program, "arm"], checksum=sha256(json.dumps(result, sort_keys=True).encode()), result=result)
                self.write(f"{folder}/{Path(program).stem}.json", json.dumps(own))
        # The stand-in saves its process where a learner has none.
        plain = learner.replace('\\"before\\": {\\"processor_seconds\\": $$}', '\\"before\\": null')
        for name in ("e2", "e2_recovery"):
            self.write(f"bin/{name}.ml", plain)
        self.commit()
        said = {study: self.replay(study) for study in ("e2-heads", "e2-climb")}
        for study, programs in (("e2-heads", [exe]), ("e2-climb", [exe, other])):
            code, text, error = said[study]
            self.assertEqual(code, 0, f"MISMATCH a replay of {study}\n{text}{error}")
            self.assertEqual([line.split()[1] for line in text.splitlines() if line.startswith("program ")], programs, f"MISMATCH programs of {study}")
        self.write("bin/e2_recovery.ml", "# broken\n")
        self.assertEqual([self.replay(study)[0] for study in ("e2-heads", "e2-climb")], [0, 2], "MISMATCH a build that a study does not need")
        self.write("bin/e2_recovery.ml", plain)
        for state in self.disks(self.root / "runs/e2-heads/report/16-7/e2.json"):
            with self.subTest(state):
                code, text, error = self.replay("e2-heads")
                self.assertEqual(code, 0, f"MISMATCH a replay with {state}\n{text}{error}")
                self.assertIn("\n1 of 1 recorded arms of e2-heads repeat, 0 differ", text, f"MISMATCH arms with {state}")
        kept = self.root.parent / "kept"
        code, text, error = self.replay("e2-heads", "--keep", str(kept))
        self.assertEqual(code, 0, f"MISMATCH a replay that keeps its results\n{text}{error}")
        own = json.loads((kept / "e2-heads/report/16-7/e2.json").read_text())
        self.assertEqual((own["command"], own["result"]["D"]), ([exe, "arm"], .5), "MISMATCH a result that was kept")
        self.assertIn("processor_seconds", own["result"], "MISMATCH the record was kept in place of the result")
        facts = json.loads((kept / "replay.json").read_text())
        self.assertEqual((facts["commit"], facts["clean"], list(facts["programs"])), (self.git("rev-parse", "HEAD"), True, [exe]), "MISMATCH what a kept replay ran")
        # A program that changes while the arms run. The results stay, but not as a whole replay.
        self.write("bin/e2.ml", plain.replace("case", f"if [ \"$1\" = arm ]; then echo >> '{self.root / exe}'; fi\ncase", 1))
        torn = self.root.parent / "torn"
        self.assertIn("MISMATCH a program changed during the replay", self.replay("e2-heads", "--keep", str(torn))[2], "MISMATCH accepted a changed program")
        self.assertEqual(sorted(p.name for p in torn.iterdir()), ["e2-heads", "unfinished.json"], "MISMATCH results of a replay that was refused")
        self.write("bin/e2.ml", plain)
        self.assertEqual(self.replay("e2-heads", "--keep", str(kept))[0], 2, "MISMATCH results of two replays in one folder")
        # Another size of the same seed, and then a stream that is on the disk alone.
        folder = self.root / "runs/e2-heads/report"
        before = self.git("rev-parse", "HEAD")
        self.write("runs/e2-heads/report/64-7/e2.json", (folder / "16-7/e2.json").read_text())
        self.write("runs/e2-heads/report/64-7/stream.json", json.dumps(dict(command=[exe, "--generate", "64", "4", "7", "9"], sha256=sha256(pairs))))
        self.land("runs/e2-heads/report/64-7")
        code, text, error = self.replay("e2-heads", "--seeds", "7")
        self.assertEqual((code, text, error), (2, "", f"NO ANSWER another commit landed after {before}, so run this again\n"), "MISMATCH a commit during the build of a replay")
        code, text, error = self.replay("e2-heads", "--seeds", "7")
        self.assertEqual(code, 0, f"MISMATCH a replay of two sizes\n{text}{error}")
        self.assertIn(f"records of commit {self.git('rev-parse', 'HEAD')}", text, "MISMATCH the commit of a replay")
        self.assertIn("\n2 of 2 recorded arms", text, "MISMATCH the arms of a commit")
        self.git("rm", "-q", "--cached", "runs/e2-heads/report/16-7/stream.json")
        self.git("commit", "-qm", "no stream")
        code, text, error = self.replay("e2-heads", "--seeds", "7")
        self.assertEqual((code, text, error), (2, "", "NO ANSWER runs/e2-heads/report/16-7 has arms and no committed stream\n"), "MISMATCH arms without a stream")
        self.commit()
        blob = self.git("rev-parse", "HEAD:runs/e2-heads/report/64-7/stream.json")
        (self.root / ".git/objects" / blob[:2] / blob[2:]).unlink()
        code, text, error = self.replay("e2-heads")
        self.assertEqual((code, text, error), (2, "", "NO ANSWER git cannot read runs/e2-heads/report/64-7/stream.json as it was committed\n"),
                         "MISMATCH a record that git cannot read")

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
        self.commit()
        self.write("bin/e2.ml", moved("*schedule=3@0,5@0"))
        self.says(1, ", 1 differ, .*\n(.*\n)*DIFFERS 64 4 .*schedule:start\n", "builds", self.first)

    def test_wrong_choices(self):
        """Every wrong choice is of one kind, and its step lies on the short stream."""
        for name, entry in (("one", "3@9:5,4@2097152:6"), ("two", "4@8:6")):
            self.record(name, [*supplied[:-1], f"wrong={entry}"])
        self.commit()
        self.write("bin/e2.ml", moved("*wrong=3@9:5,4@15000:6"))
        self.says(1, ", 1 differ, .*\n(.*\n)*DIFFERS 64 4 .*wrong\n", "builds", self.first)

    def test_restarts(self):
        """Every list of restarts is of one kind. On the short stream it rises from one, without a step twice."""
        for name, entry in (("one", "9,10,2097152,2097153"), ("two", "4000000")):
            self.record(name, [*supplied[:-1], f"restarts={entry}"])
        self.commit()
        self.write("bin/e2.ml", moved("*restarts=1,7500"))
        self.says(1, ", 1 differ, .*\n(.*\n)*DIFFERS 64 4 .*restarts\n", "builds", self.first)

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
            self.write("bin/e2.ml", planted("--generate\\ *) exit 2", program))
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
