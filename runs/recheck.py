"""Read off whether recorded runs of the workshop studies still count for this checkout. The
rule itself is in runs/README.md. The records are those of the last commit, whatever the disk holds.

  records STUDY...    whether every record of a study came from the bin/e2.exe that this checkout
                      builds
  builds OLD [NEW]    whether two builds of bin/e2.exe differ on any recorded kind of command, each
                      on one short stream. A build is a program file or a commit. NEW is this
                      checkout unless given. The arms of --supplied accept only the usual length or
                      4 or 16 times it, so they alone run on a stream as long as a recorded one

Exit status 0 says that nothing differs, 1 that something does and 2 that there is no answer: a
record that is cut short, lacks a field or names no program, a study without a record, a build that failed, a commit that lands before the program is built, a command that neither program takes. If something differs
and something else has no answer, the status is 1 and both are printed. A study with a file that
cannot be read as a record gets no other answer.

Run it from the root of the checkout under opam exec. It builds the program under _build, and a
commit in a temporary directory. It writes nothing else.
"""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile

exe = "_build/default/bin/e2.exe"
# What a program prints of the machine and the compiler, not of the learner.
machine = ("processor_seconds", "steps_per_second", "peak_heap_bytes", "ocaml", "host_id")
# Pulls of a short stream by size, for the trained cells and for all others. At 16 drawers items
# arrive, look and go within it. At the other sizes none arrives in a time that is worth the wait.
short = {"16": (30000, 150000), "64": (12000, 15000), "256": (None, 12000)}


class NoAnswer(Exception):
    pass


def call(command, **more):
    """What a command prints. One that cannot run or fails leaves the question open."""
    try:
        return subprocess.run(command, check=True, capture_output=True, **more).stdout
    except (OSError, subprocess.CalledProcessError) as error:
        said = getattr(error, "stderr", None) or b""
        raise NoAnswer(f"{' '.join(map(str, command))}: {error} {said.decode(errors='replace')[-600:]}") from None


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def built(programs=(exe,), root="."):
    """Build programs from the source in root and give the checksum of each. A program that lies
    under _build may be older than the source beside it, so nothing here trusts one unbuilt."""
    where = {k: v for k, v in os.environ.items() if k != "DUNE_BUILD_DIR"}
    call(["dune", "build", "--root", ".", *(p.removeprefix("_build/default/") for p in programs)], cwd=root, env=where)
    return {p: sha256((Path(root) / p).read_bytes()) for p in programs}


def head():
    """The last commit. A run reads every record from the one that it found first."""
    return call(["git", "rev-parse", "--verify", "HEAD^{commit}"]).decode().strip()


def announce(programs, commit):
    """Print the commit, whether the tree is clean, and the checksum of each program after building
    it. Return the checksums. The records are read from that commit, so say so too. If another has
    landed since the run began, the program may be of either, so nothing is said."""
    own = built(programs) if programs else {}
    changed = call(["git", "status", "--porcelain", "--untracked-files=normal"]).decode().splitlines()
    if head() != commit:
        raise NoAnswer(f"another commit landed after {commit}, so run this again")
    print("commit", commit)
    print("tree clean" if not changed else f"TREE NOT CLEAN, {len(changed)} paths: " + ", ".join(line[3:] for line in changed[:5]))
    for path, checksum in own.items():
        print("program", path, checksum, flush=True)
    print(f"records of commit {commit}, not of the disk", flush=True)
    return own


# Records.

def generator(command):
    """The command that makes the stream of a run, or the command itself if it makes one."""
    first, *rest = command[1:]
    if first.startswith("--generate"):
        return command
    if first == "--supplied":
        n, seed, steps, *_ = rest
        return [command[0], "--generate", n, "4", seed, steps]
    (group, seed, steps), words = rest[:3], rest[3:]
    before = [w.removeprefix("change=").split(":")[0] for w in words if w.startswith("change=")]
    return [command[0], "--generate-change" if before else "--generate", first, group, seed, *before, steps]


def committed(study, commit):
    """The records of a study in a commit: each JSON file in a folder of its folder, with
    the name of its content. The settings, choices and verdicts lie one level above. A search of
    the disk could miss one, since links, permissions and Git's own settings can hide a file."""
    folder = Path("runs", study)
    tree = call(["git", "ls-tree", "-r", "-z", commit, "--", str(folder)]).decode().split("\0")[:-1]
    files = {Path(path): entry.split()[2] for entry, path in (line.split("\t", 1) for line in tree)}
    return {p: files[p] for p in sorted(files) if p.suffix == ".json" and p.parent != folder}


def contents(files):
    """Each of these files with its bytes, one at a time."""
    with subprocess.Popen(["git", "cat-file", "--batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE) as git:
        for path, name in files.items():
            git.stdin.write(name.encode() + b"\n")
            git.stdin.flush()
            head = git.stdout.readline().split()
            if head[1:2] != [b"blob"]:
                raise NoAnswer(f"git cannot read {path} as it was committed")
            yield path, git.stdout.read(int(head[2]))
            git.stdout.read(1)


def recorded(study, commit):
    """Each record of a study with its path and its command, one at a time. The rules for a record
    are those of runs/README.md, and one that breaks them leaves the question open."""
    for path, data in contents(committed(study, commit)):
        try:
            record = json.loads(data)
        except ValueError:
            raise NoAnswer(f"{path} was cut short") from None
        if not isinstance(record, dict):
            raise NoAnswer(f"{path} is no record")
        needs = ("checksum", "inputs", "result")
        if "program" in record:
            needs += ("program", "command", "sha256")
        elif path.name == "stream.json" and path.parts[1] in ("e2", "e2-reach"):
            needs = ()
        lacks = [k for k in needs if record.get(k) is None]
        if lacks:
            raise NoAnswer(f"{path} is no record, it lacks {' '.join(lacks)}")
        result = record.get("result")
        command = record.get("command") or isinstance(result, dict) and result.get("command")
        if not command or not isinstance(command, list):
            raise NoAnswer(f"{path} is no record, it names no command")
        yield path, record, command


def records(study, commit, program, e2):
    """Print where the records of a study came from. Return what differs and what stays open."""
    by, wrong, unknown = defaultdict(list), [], []
    for path, r, _ in recorded(study, commit):
        by[r.get("program")].append(path)
        # A record that names its program holds one digest over that, its command and its stream.
        if "checksum" in r and r["checksum"] != e2["checksum"](r["result"]) or (
                "program" in r and r["inputs"] != e2["digest"]([r["program"], r["command"], r["sha256"]])):
            wrong.append(f"{path} was edited")
    if not by:
        raise NoAnswer(f"no record in runs/{study} of commit {commit}")
    print(f"{study}: {sum(map(len, by.values()))} records", flush=True)
    for own, paths in by.items():
        what = "that name no program" if own is None else f"by {own}, " + ("the program built here" if own == program else "ANOTHER PROGRAM")
        print(f"  {len(paths)} {what}, first {paths[0]}", flush=True)
    if None in by:
        unknown.append(f"{len(by[None])} records of {study} name no program")
    wrong += [f"{len(paths)} records of {study} by {own}" for own, paths in by.items() if own not in (None, program)]
    return wrong, unknown


# Builds.

def kind(command):
    """What two commands must share to be of one kind: everything but the seed, the length, the
    step size and the pulls that a schedule, a change or a wrong choice names. A schedule says whether its items are
    there from the start, since that is another path through the program."""
    first, *rest = command[1:]
    if first.startswith("--generate"):
        return first, *rest[:2]
    if first == "--supplied":
        return first, rest[0], rest[3]
    group, _, _, *words = rest
    del words[5]

    def named(word):
        if word.startswith("schedule="):
            start = {entry.endswith("@0") for entry in word.split(",")}
            return "schedule:" + ("start" if start == {True} else "later" if start == {False} else "both")
        if word.startswith("wrong="):
            return "wrong"
        return "change:" + word.split(":")[1] if word.startswith("change=") else word

    return first, group, *map(named, words)


def shorten(command):
    """The same command on a short stream."""
    if command[1].startswith("--generate"):
        name, n, group = command[1:4]
        steps = str(short[n][1])
        return [command[0], name, n, group, "20031", *([steps] if name == "--generate-change" else []), steps]
    if command[1] == "--supplied":
        n = command[2]
        return [command[0], "--supplied", n, "20031", str(65536*int(n)), *command[5:]]
    n, group, _, steps, *words = command[1:]
    own = short[n][words[0] not in ("trace", "gru")]

    def fit(word):
        if word.startswith("schedule="):
            entries = (e.split("@") for e in word.removeprefix("schedule=").split(","))
            return "schedule=" + ",".join(f"{host}@{int(at)*own//int(steps)}" for host, at in entries)
        if word.startswith("wrong="):
            # The step stays where it can, since only the recorded one is that of an item.
            entries = (e.replace("@", ":").split(":") for e in word.removeprefix("wrong=").split(","))
            return "wrong=" + ",".join(f"{host}@{min(int(born), own)}:{pull}" for host, born, pull in entries)
        return f"change={own}:{word.split(':')[1]}" if word.startswith("change=") else word

    return [command[0], n, group, "20031", str(own), *map(fit, words)]


def kinds(commit):
    """One short command for each recorded kind, and how many records other programs made."""
    out, others = {}, Counter()
    names = call(["git", "ls-tree", "--name-only", commit, "runs/"]).decode().splitlines()
    # Git lists e2 last. The first record of a kind gives its step size, so the order is fixed here.
    studies = sorted(Path(name).name for name in names if Path(name).name.startswith("e2"))
    for path, _, command in (item for study in studies for item in recorded(study, commit)):
        if command[0] != exe:
            others[command[0]] += 1
            continue
        try:
            for own in (command, generator(command)):
                out.setdefault(kind(own), shorten(own))
        except (IndexError, KeyError, ValueError):
            raise NoAnswer(f"unknown command in {path}: {' '.join(command)}") from None
    if not out:
        raise NoAnswer("no recorded command")
    # The study of a changed world asks for these too, and saves them with its streams.
    for name, n, group in [k for k in out if k[0] == "--generate-change"]:
        out["--places", n, group] = [exe, "--places", n, group, "20031"]
    return out, others


def said(program, command, data=None):
    """What a program prints, or None if it refuses the command."""
    done = subprocess.run([program, *command[1:]], input=data, capture_output=True)
    return done.stdout if done.returncode == 0 else None


def settled(result):
    """A result without the figures of the machine, at any depth."""
    return {k: settled(v) if isinstance(v, dict) else v for k, v in result.items() if k not in machine}


def compare(old, new, command, explain):
    """How two programs differ on a command: a list of lines, empty if they do not. One file on
    both sides runs once, which still says whether it takes the command."""
    makes = command[1].startswith("--") and command[1] != "--supplied"
    data = b"" if makes else next((made for p in (old, new) if (made := said(p, generator(command)))), None)
    if data is None:
        raise NoAnswer("neither program makes its stream")
    one = said(old, command, data)
    two = one if new == old else said(new, command, data)
    if one is None and two is None:
        raise NoAnswer("neither program takes it")
    if one is None or two is None:
        return [f"only the {'new' if one is None else 'old'} program takes it"]
    if one == two:
        return []
    if makes:
        return ["another stream"]
    try:
        one, two = (settled(json.loads(v)) for v in (one, two))
    except ValueError:
        raise NoAnswer("a program printed no record") from None
    return [] if one == two else list(explain(one, two))


def builds(old, new, commit, workers):
    if sha256(Path(old).read_bytes()) == sha256(Path(new).read_bytes()):
        print("the two programs are the same byte for byte, so each command runs once", flush=True)
        new = old
    every, others = kinds(commit)
    explain = runpy.run_path("runs/e2-grouping/check.py")["explain"]
    wrong, unknown = [], []

    def one(job):
        name, command = job
        try:
            return name, compare(old, new, command, explain), None
        except NoAnswer as error:
            return name, [], str(error)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        for name, lines, why in pool.map(one, every.items()):
            if lines:
                wrong.append(" ".join(name))
                print("\n  ".join([f"DIFFERS {' '.join(name)}", *lines]), flush=True)
            if why:
                unknown.append(f"{' '.join(name)}: {why}")
    print(f"{len(every)} kinds of command, {len(wrong)} differ, {len(unknown)} without an answer", flush=True)
    for program, count in others.items():
        print(f"not compared: {program}, which made {count} records", flush=True)
    return wrong, unknown


def program(name, folder):
    """The file of a build: a commit built in a folder of its own, or a copy of a program."""
    if Path(name).is_file():
        folder.mkdir()
        print(f"{name}: {sha256(Path(name).read_bytes())}", flush=True)
        return shutil.copy(name, folder / "e2.exe")
    commit = call(["git", "rev-parse", "--verify", "--quiet", f"{name}^{{commit}}"]).decode().strip()
    folder.mkdir()
    call(["tar", "-x", "-C", str(folder)], input=call(["git", "archive", commit, "--", ":(exclude)runs"]))
    print(f"{name}: commit {commit}, {built(root=folder)[exe]}", flush=True)
    return str(folder / exe)


def main(words=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    does = parser.add_subparsers(dest="does", required=True)
    part = does.add_parser("records")
    part.add_argument("study", nargs="+")
    part = does.add_parser("builds")
    part.add_argument("old")
    part.add_argument("new", nargs="?")
    part.add_argument("--workers", type=int, choices=range(1, 5), default=2)
    args = parser.parse_args(words)
    wrong, unknown = [], []
    try:
        commit = head()
        if args.does == "records":
            own = announce([exe], commit)[exe]
            e2 = runpy.run_path("runs/e2/study.py")
            for study in args.study:
                try:
                    differs, open_ = records(study, commit, own, e2)
                except NoAnswer as error:
                    differs, open_ = [], [str(error)]
                wrong += differs
                unknown += open_
            good = "every record came from the program built here"
        else:
            with tempfile.TemporaryDirectory() as folder:
                # A program file may be the one that building this checkout replaces.
                old = program(args.old, Path(folder) / "old")
                announce([] if args.new else [exe], commit)
                new = program(args.new or exe, Path(folder) / "new")
                wrong, unknown = builds(old, new, commit, args.workers)
            good = "the two builds do the same on every recorded kind of command, on short streams"
    except NoAnswer as error:
        unknown.append(str(error))
    # An error of this script is no answer either, and must not leave with the status of one.
    except Exception as error:
        unknown.append(repr(error))
    for line in wrong:
        print("DIFFERS", line)
    for line in unknown:
        print("NO ANSWER", line)
    if not wrong and not unknown:
        print("SAME:", good)
    return 1 if wrong else 2 if unknown else 0


if __name__ == "__main__":
    sys.exit(main())
