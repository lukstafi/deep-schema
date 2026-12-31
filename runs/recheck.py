"""Read off whether recorded runs of the workshop studies still count for this checkout. The
rule itself is in runs/README.md. The records are those of the last commit, whatever the disk holds.

  records STUDY...    whether every record of a study came from the bin/e2.exe that this checkout
                      builds
  conclusions STUDY   whether the study's own functions give its committed choices, tables and
                      verdicts again from its records, whose commands must be those that the study
                      asks for now. With --from DIR... the results that runs/e2-grouping/check.py
                      --replay STUDY --keep DIR left there stand in the records instead. Then it
                      says how far each figure moves, and which choice or verdict flips
  builds OLD [NEW]    whether two builds of bin/e2.exe differ on any recorded kind of command, each
                      on one short stream. A build is a program file or a commit. NEW is this
                      checkout unless given. The arms of --supplied accept only the usual length or
                      4 or 16 times it, so they alone run on a stream as long as a recorded one

Exit status 0 says that nothing differs, 1 that something does and 2 that there is no answer: a
record that is cut short, lacks a field or names no program, a study without a record, a build that failed, a commit that lands before the program is built, a command that neither program takes, an output that is not what its command asks for, a replay without all arms of its study. If something differs
and something else has no answer, the status is 1 and both are printed. A study with a file that
cannot be read as a record gets no other answer.

An output of a build is first read as what its command asks for, and only then compared. These are
the forms that count. Anything else gives no answer, also if both programs print the same.
  a stream    as many pulls as the command says, each a pair that the size has, in one byte up to
              64 drawers and in two above, low byte first
  --places    one JSON list with each drawer once
  a learner   one JSON object without a repeated name or a number that is not finite. Its
              stream_digest is that of the stream it was given. Its blocks are a list, each with a
              later step than the one before, first in a list or under steps. There may be none only
              if failed holds a step. All these steps lie within the stream
The figures in a result are not judged. Two programs that print the same wrong one count as equal.

Run it from the root of the checkout under opam exec. It builds the program under _build, and a
commit in a temporary directory. It writes nothing else.
"""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import csv
import hashlib
import io
import json
from math import isfinite
import os
from pathlib import Path
import platform
import re
import runpy
import shutil
import struct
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


def announce(programs, commit, keep=None):
    """Print the commit, whether the tree is clean, and the checksum of each program after building
    it. Return the checksums. The records are read from that commit, so say so too. If another has
    landed since the run began, the program may be of either, so nothing is said. With a new folder
    to keep results in, make it and leave the same facts there, as those of an unfinished replay."""
    own = built(programs) if programs else {}
    changed = call(["git", "status", "--porcelain", "--untracked-files=normal"]).decode().splitlines()
    if head() != commit:
        raise NoAnswer(f"another commit landed after {commit}, so run this again")
    print("commit", commit)
    print("tree clean" if not changed else f"TREE NOT CLEAN, {len(changed)} paths: " + ", ".join(line[3:] for line in changed[:5]))
    for path, checksum in own.items():
        print("program", path, checksum, flush=True)
    print(f"records of commit {commit}, not of the disk", flush=True)
    if keep:
        Path(keep).mkdir()
        facts = dict(commit=commit, clean=not changed, programs=own, machine=f"{platform.system()} {platform.machine()}")
        (Path(keep) / "unfinished.json").write_text(json.dumps(facts) + "\n")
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
    step size and the pulls that a schedule, a change, a wrong choice or a list of restarts names. A schedule says whether its items are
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
        if word.startswith("restarts="):
            return "restarts"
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
        if word.startswith("restarts="):
            # They have to rise from one, and many of them can fall on one step of a short stream.
            entries = {max(1, int(at)*own//int(steps)) for at in word.removeprefix("restarts=").split(",")}
            return "restarts=" + ",".join(map(str, sorted(entries)))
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


def pulls(command, data):
    """The pairs of a stream, or None if these bytes are not what its command asks for."""
    _, n, _, _, *lengths = command[1:]
    # Each part of a stream starts with a pull that no step counts.
    count, wide = sum(int(steps) + 1 for steps in lengths), int(n) > 64
    if len(data) != count*(1 + wide):
        return None
    pairs = struct.unpack(f"<{count}H", data) if wide else data
    return pairs if max(pairs) < 4*int(n) else None


def whole(pairs):
    """A JSON object whose names all differ."""
    if len(dict(pairs)) != len(pairs):
        raise ValueError("a repeated name")
    return dict(pairs)


def finite(word):
    """A number with a point or an exponent, or one of the words that Python reads as a number."""
    if not isfinite(float(word)):
        raise ValueError(f"the number {word}")
    return float(word)


def steps(blocks):
    """The step of each block, or None where there is none."""
    return [b[0] if isinstance(b, list) and b else b.get("steps") if isinstance(b, dict) else None for b in blocks]


def read(command, printed, data):
    """What a program printed for a command, after reading data, in one of the forms at the head of
    this file. What has none of them is a ValueError, which says why."""
    if command[1] in ("--generate", "--generate-change"):
        if pulls(command, printed) is None:
            raise ValueError("it is no stream of this size and length")
        return printed
    out = json.loads(printed, object_pairs_hook=whole, parse_float=finite, parse_constant=finite)
    if command[1] == "--places":
        if not isinstance(out, list) or any(type(d) is not int for d in out) or sorted(out) != list(range(int(command[2]))):
            raise ValueError("it does not place each drawer once")
        return out
    if not isinstance(out, dict):
        raise ValueError("it is no object")
    if out.get("stream_digest") != hashlib.md5(data).hexdigest():
        raise ValueError("it does not name the stream that it was given")
    _, n, *_ = generator(command)[1:]
    within = range(len(data)//(2 if int(n) > 64 else 1))
    failed = out.get("failed", "")
    if failed is not None and (type(failed) is not int or failed not in within):
        raise ValueError("it does not say whether the learner failed")
    if not isinstance(out.get("blocks"), list) or failed is None and not out["blocks"]:
        raise ValueError("it has no blocks")
    at = steps(out["blocks"])
    if any(type(step) is not int or step not in within for step in at) or sorted(set(at)) != at:
        raise ValueError("a block without a step of its own")
    return out


def compare(old, new, command, explain):
    """How two programs differ on a command: a list of lines, empty if they do not. One file on
    both sides runs once, which still says whether it takes the command."""
    makes = command[1].startswith("--") and command[1] != "--supplied"
    source = generator(command)
    # A program that makes no stream is told by the kind of its generator.
    data = b"" if makes else next((made for p in (old, new) if (made := said(p, source)) is not None and pulls(source, made)), None)
    if data is None:
        raise NoAnswer("neither program makes its stream")
    one = said(old, command, data)
    two = one if new == old else said(new, command, data)
    if one is None and two is None:
        raise NoAnswer("neither program takes it")
    results = {}
    for side, printed in (("old", one), ("new", two)):
        try:
            if printed is not None:
                results[side] = read(command, printed, data)
        except ValueError as error:
            raise NoAnswer(f"the {side} program printed no result: {error}") from None
    if len(results) == 1:
        return [f"only the {next(iter(results))} program takes it"]
    one, two = results.values()
    if makes:
        return [] if one == two else ["another stream"]
    one, two = settled(one), settled(two)
    if one == two:
        return []
    try:
        return list(explain(one, two))
    except Exception as error:
        # A number too large to divide, say. That the results differ is known all the same.
        return [f"the results differ, but not how far: {error!r}"]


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
        # Whatever this script cannot do with one command, the others keep their answers.
        except Exception as error:
            return name, [], repr(error)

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


# Conclusions.

def summaries(folder):
    """The choices, verdicts and tables of a study, which its own functions write."""
    return {p.name: p.read_text() for p in sorted(folder.iterdir())
            if p.suffix == ".csv" or p.suffix == ".json" and "settings" not in p.name}


def rebuilt(clone, study):
    """The summaries that the records in a clone give, and what stopped the study, if anything did."""
    folder = clone / "runs" / study
    for name in summaries(folder):
        (folder / name).unlink()
    done = subprocess.run([sys.executable, "-B", "runs/rebuild.py", study], cwd=clone, capture_output=True, text=True)
    why = [] if done.returncode == 0 else [f"{study} stopped: {(done.stderr.strip().splitlines() or ['no reason given'])[-1]}"]
    return summaries(folder), why


def cells(text):
    """A table by line and column, with numbers as numbers, also those within a cell, as in 8=0.25."""
    def value(cell):
        for read in (int, float):
            try:
                return read(cell)
            except ValueError:
                pass
        parts = re.split("[ =]", cell)
        return dict(enumerate(map(value, parts))) if len(parts) > 1 else cell or None

    header, *rows = csv.reader(io.StringIO(text))
    return dict(columns=dict(enumerate(header)), lines={i: dict(zip(header, map(value, row))) for i, row in enumerate(rows, 2)})


def moves(file, old, new, helpers):
    """Each difference between two versions of a summary: what kind it is, its size and its place."""
    judged = file.endswith(".json")
    if judged:
        # The digest of the code that a choice names is no result.
        old, new = ({k: v for k, v in json.loads(text).items() if k != "code"} for text in (old, new))
    else:
        old, new = cells(old), cells(new)
    for place, a, b in helpers["changes"](old, new):
        shown = f"{file} {helpers['name'](place)} {a} -> {b}"
        # A choice may be a number of a grid.
        if judged and {"step", "parameters"} & set(place):
            yield "flip", 0, shown
        elif {type(a), type(b)} <= {int, float} and float in (type(a), type(b)):
            size = abs(a - b)/abs(a) if a else float("inf")
            yield "last" if size <= helpers["rounding"] else "number" if judged else "figure", size, shown
        elif judged and not ({type(a), type(b)} <= {int, float, type(None)} and place[-1] != "length"):
            yield "flip", 0, shown
        else:
            yield "number" if judged else "figure", 0, shown


def told(study, committed, new, helpers):
    """Print how the summaries differ from the committed ones. Return what differs."""
    found = sorted((move for file, text in committed.items() if file in new for move in moves(file, text, new[file], helpers)),
                   key=lambda move: -move[1])
    out = []
    for kind, what in (("flip", "choices or verdicts"), ("number", "other numbers beside a choice or verdict"), ("figure", "entries of tables")):
        own = [shown for k, _, shown in found if k == kind]
        print("\n    ".join([f"  {what} that changed: {len(own)}", *own[:5], *(["..."] if len(own) > 5 else [])]), flush=True)
        out += [f"{study}: {len(own)} {what} changed"] if own else []
    last = [size for kind, size, _ in found if kind == "last"]
    print(f"  numbers that moved by at most {helpers['rounding']:g} of their size: {len(last)}" + (f", the largest by {max(last):.2g}" if last else ""), flush=True)
    return out


def replace(clone, study, folders, checksum):
    """Put the results of a replay into the records of a clone. Return how many arms have none."""
    arms = {p for p in (clone / "runs" / study).glob("*/**/*.json") if p.name not in ("stream.json", "count.json")}
    done, differ, programs = set(), 0, {}
    for folder in map(Path, folders):
        try:
            facts = json.loads((folder / "replay.json").read_text())
            print(f"replay {folder}: {json.dumps(facts)}", flush=True)
            for name, own in facts["programs"].items():
                if programs.setdefault(name, own) != own:
                    raise NoAnswer(f"{folder} ran another {name} than the replay before it")
            for path in sorted((folder / study).glob("*/**/*.json")):
                there, new = clone / "runs" / path.relative_to(folder), json.loads(path.read_text())
                if there not in arms or there in done:
                    raise NoAnswer(f"{path} belongs to no arm, or to one that another replay has too")
                record = json.loads(there.read_text())
                old = record["result"]
                if new["command"] != record["command"] or new["result"]["stream_digest"] != old["stream_digest"]:
                    raise NoAnswer(f"{path} had another command or stream than the record")
                # A table may show the times of the machine, which are the recorded ones here.
                result = settled(new["result"]) | {k: v for k, v in old.items() if k in machine}
                if isinstance(result.get("before"), dict):
                    result["before"] |= {k: v for k, v in old["before"].items() if k in machine}
                differ += checksum(result) != record["checksum"]
                there.write_text(json.dumps(record | dict(checksum=checksum(result), result=result)))
                done.add(there)
        except (OSError, ValueError, KeyError) as error:
            raise NoAnswer(f"{folder} holds no whole replay of {study}: {error!r}") from None
    print(f"{len(done)} of {len(arms)} arms replaced, {differ} of them by another result", flush=True)
    return len(arms - done)


def conclusions(study, folders, commit):
    """Rebuild a study in a clone, from its records and then with the results of a replay."""
    helpers, checksum = runpy.run_path("runs/e2-grouping/check.py"), runpy.run_path("runs/e2/study.py")["checksum"]
    with tempfile.TemporaryDirectory() as temporary:
        clone = Path(temporary) / "clone"
        call(["git", "clone", "-q", "--shared", "--no-checkout", ".", str(clone)])
        call(["git", "checkout", "-q", "--detach", commit], cwd=clone)
        known = runpy.run_path(str(clone / "runs/rebuild.py"))
        if study not in known["studies"]:
            why = known["left_out"].get(study)
            raise NoAnswer(f"conclusions leaves out {study}, since {why}" if why else
                           f"runs/rebuild.py does not name {study}. conclusions covers {' '.join(known['studies'])}, and leaves out {' '.join(known['left_out'])}")
        # Two studies make their streams again.
        if Path(exe).exists():
            (clone / exe).parent.mkdir(parents=True)
            shutil.copy(exe, clone / exe)
        before = summaries(clone / "runs" / study)
        for name in known["no_arm"].get(study, ()):
            del before[name]
            print(f"not compared: {name}, which reads no arm", flush=True)

        def rebuild(what):
            print(f"{study}, {what}", flush=True)
            new, why = rebuilt(clone, study)
            return told(study, before, new, helpers), why + [f"{study} did not write {name}" for name in before if name not in new] + [
                f"{study} wrote {name}, which is not in the commit" for name in new if name not in before]

        wrong, unknown = rebuild("from its records")
        if not folders:
            return wrong, unknown
        if wrong or unknown:
            return [], [*wrong, *unknown, f"{study} does not give its committed tables from its own records, so a replay says nothing"]
        left = replace(clone, study, folders, checksum)
        wrong, unknown = rebuild("with the replay")
        if left:
            unknown.append(f"{left} arms of {study} have no result there, so the recorded ones stood in")
        elif not unknown and not any("choices or verdicts" in line for line in wrong):
            judged = [name for name in before if name.endswith(".json")]
            print(f"  EVERY CHOICE AND VERDICT STANDS in {' '.join(judged)}" if judged else f"  {study} saved no choice or verdict, so only its tables were compared", flush=True)
    return wrong, unknown


def main(words=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    does = parser.add_subparsers(dest="does", required=True)
    part = does.add_parser("records")
    part.add_argument("study", nargs="+")
    part = does.add_parser("conclusions")
    part.add_argument("study")
    part.add_argument("--from", nargs="+", metavar="DIR", dest="folders", default=[], help="folders that check.py --replay STUDY --keep made")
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
        elif args.does == "conclusions":
            announce([exe], commit)
            wrong, unknown = conclusions(args.study, args.folders, commit)
            good = "every choice, table and verdict stands" + (", but for last digits at most" if args.folders else " as committed")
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
