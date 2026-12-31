"""Check the grouping counts against their streams, or the older studies against this
code. By default no learner runs: make the stream behind every count.json again, of the seeds
that made the choice and of those that report, compare its digest, rebuild the selections straight
from the definitions in docs/experiments.md and compare them too. With
--replay and the name of one study, rerun each of its recorded arms and compare the
results without times, heap or host. With --quick or --seeds only a piece of the study
runs, and the closing count says how many arms it skipped. The trained cells at 64 drawers
in e2/confirmation and e2-fresh run only with --cells, since they take up to 52 minutes a seed. Only the
whole study is evidence that the records repeat, in one run or in pieces that share no seed
and skip none. A replay takes the records of the last commit, whatever the disk holds. First it
builds the programs that it runs, and says at which commit, whether the tree is clean and the
checksum of each. It starts from the arms: without a committed stream beside each, or if git
cannot read a record, a program does not build or another
commit lands meanwhile, it gives no answer and leaves with status 2.
The files count.json are no arms. The comparison is exact. Under an arm that differs, a few lines say how far
its numbers moved and whether anything but a rounded number changed. They do not alter the
verdict.

Reads fixed records and writes nothing but the folder of --keep, which must be new and gets each
result for runs/recheck.py conclusions. Takes one of thirteen folder names and seeds that the
study recorded, and refuses any other. A seed brings all its arms, in every phase and at
every size, or in both worlds of e1-startup. A piece keeps no note of what ran before it.
Runs only the generators and learners built in this checkout, and refuses a record that
names another program. The records of e1-startup hold no checksum, so an edited one is not
told from an arm that differs.
"""
import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
import hashlib
from itertools import takewhile
import json
from math import inf, isclose, log
from pathlib import Path
import re
import runpy
import shlex
import struct
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import recheck  # noqa: E402

root = Path("runs/e2-grouping")
programs = ("_build/default/bin/e2.exe", "_build/default/bin/e2_recovery.exe")
chains = "_build/default/bin/e1_chain.exe"
studies = ("e2-recovery", "e2-climb", "e2-grouping", "e2-reach", "e2-found", "e2-heads", "e2-clock",
           "e2/confirmation", "e2-supplied", "e2-fresh", "e2-copies", "e2-change", "e1-startup")


def causes(n):
    """Each host with its kind and the pulls that touch its cause, for groups of four."""
    groups = [("convention", range(8*g, 8*g + 8)) for g in range(n//8)]
    return groups + [("sticking", range(2*d, 2*d + 2)) for d in range(n//2, 3*n//4)]


def watch(pairs, hosts, window):
    """For each host its outcomes, and those that followed each recent last pair."""
    outcomes, after = defaultdict(list), defaultdict(list)
    for t in range(1, len(pairs)):
        host, obs = divmod(pairs[t], 2)
        if host in hosts:
            outcomes[host].append(obs)
            latest = {p // 2: p for p in pairs[max(0, t-window):t]}
            for p in latest.values():
                after[host, p].append(obs)
    return outcomes, after


def gain(groups):
    """Sum over the groups of size times the divergence of their opening rate."""
    every = [obs for g in groups for obs in g]
    base = sum(every)/len(every)
    total = 0
    for g in groups:
        rate = sum(g)/len(g) if g else 0
        for p, q in ((rate, base), (1-rate, 1-base)):
            total += len(g)*p*log(p/q) if p else 0
    return total


def judge(rule, actions, outcomes, failure, success):
    """Whether the action gets its own lines, its evidence and whether examples run short."""
    test, level, _ = rule.split(":")
    recent, base = failure + success, sum(outcomes)/len(outcomes)
    opened = sum(outcomes) - sum(recent)
    rest = [1]*opened + [0]*(len(outcomes) - len(recent) - opened)
    nats = gain([failure, success, rest])
    short = min(len(failure), len(success)) < 24
    if test == "evidence":
        return nats > log(actions/float(level)), nats, short
    change = 0 if short else sum(abs(sum(g)/len(g) - base) for g in (failure, success))/2
    return change > float(level), nats, short


def rebuild(pairs, n, rule):
    actions, reach = 2*n, rule.split(":")[2]
    window = max(1, actions//int(reach[2:])) if reach.startswith("A/") else int(reach)
    found = {}
    rows = causes(n)
    outcomes, after = watch(pairs, {pulls[0] for _, pulls in rows}, window)
    for kind in ("convention", "sticking"):
        out = dict(true=0, missed=[], short=0, extra=[], weakest=float("inf"), strongest=0)
        for host, pulls in ((p[0], p) for k, p in rows if k == kind):
            for a in range(actions):
                chosen, nats, short = judge(rule, actions, outcomes[host], after[host, 2*a], after[host, 2*a+1])
                if a in pulls:
                    out["true"] += 1
                    out["weakest"] = min(out["weakest"], nats)
                    if not chosen:
                        out["missed"].append([host, a])
                        out["short"] += short
                else:
                    out["strongest"] = max(out["strongest"], nats)
                    if chosen:
                        out["extra"].append([host, a])
        found[kind] = out
    return found


def compare(rule, found, recorded):
    for kind, out in found.items():
        for k, v in out.items():
            r = recorded[kind][k]
            if not (isclose(v, r, rel_tol=1e-9, abs_tol=1e-9) if k in ("weakest", "strongest") else v == r):
                raise ValueError(f"MISMATCH {rule} {kind} {k}")


def inventory():
    """The command behind each count, by its folder. The choice weighed every rule at three waits,
    and the reports count those of the arms at the one that the learner uses."""
    study = runpy.run_path(str(root / "study.py"))
    winner = json.loads((root / "selection.json").read_text())["winner"]
    rules = dict.fromkeys(study["arms"](winner).values())
    out = {f"choose/{n}-{seed}": [study["exe"], str(n), str(seed), "32,64,128", *study["grid"]]
           for n in study["report"] for seed in study["settings"]["choose"]}
    return out | {f"report/{n}-{seed}": [study["exe"], str(n), str(seed), "32", *rules]
                  for n, seeds in (study["report"] | study["count"]).items() for seed in seeds}


def recount(job):
    name, command = job
    folder = root / name
    record = json.loads((folder / "count.json").read_text())
    exe, n, seed, shares, *rules = command
    waits = shares.split(",")
    counted = record["result"]["waits"]
    if record["command"] != command or counted.keys() != set(waits) or any(list(own) != rules for own in counted.values()):
        raise ValueError(f"MISMATCH {folder} command")
    # A wait is a share of the budget, so the least one watches longest. The digest covers all of that.
    longest = min(waits, key=int)
    data = subprocess.check_output([exe, "--pairs", n, seed, longest])
    if len(data) != 2*(65536*int(n)//int(longest) + 1) or hashlib.md5(data).hexdigest() != record["result"]["prefix_digest"]:
        raise ValueError(f"MISMATCH {folder} stream")
    pairs = [pair for pair, in struct.iter_unpack("<H", data)]
    for wait in waits:
        for rule in rules:
            compare(rule, rebuild(pairs[:65536*int(n)//int(wait) + 1], int(n), rule), counted[wait][rule])
    return name


def piece(streams, quick, seeds):
    """The seeds to rerun, from the group and seed of each stream. A group is a phase and a
    size, or a phase and a world. Quick takes the lowest seed of each."""
    recorded, lowest = set(), {}
    for group, seed in streams:
        recorded.add(seed)
        lowest[group] = min(seed, lowest.get(group, seed))
    unknown = set(seeds or ()) - recorded
    if unknown:
        raise ValueError(f"MISMATCH no record on seeds {sorted(unknown)}")
    return set(lowest.values()) if quick else set(seeds or recorded)


def trained_cell(command):
    """Whether bin/e2.ml was asked for the trace cell or the GRU at 64 drawers."""
    return command[1] == "64" and command[5:6] in (["trace"], ["gru"])


# Two machines have moved a stable learner's numbers by up to 1.5e-9 of their size. One
# more answer outside the unit interval moves a block's share of them by at least 7e-7.
rounding = 1e-8


# Where bin/e2.ml, bin/e2_recovery.ml and bin/e1_chain.ml write a fraction. A whole fraction prints without a
# point, so the text alone cannot tell it from a step or a count. A number at any other place
# is taken for an integer unless it has a point.
fractions = re.compile(r"""(before\.)? (
    (.*\.)? (D|selection|head|item|coin|variance|offset|slope|largest)
    | .*\. (bias|line) \[\d+\]
    | (grid|.*\.gaps) \[\d+\]\[1\]
    | growth\.events \[\d+\]\[3\] | growth\.remaining \[\d+\]\[2\]
    | after \[\d+\]\[[1-4]\]
    | (blocks\[\d+\]|final) (\[[1-5]\] | \[6\]\[\d+\] | \[7\]\[\d+\]\[3\])
    | (whole|half)\.\w+ | blocks\.\w+\[\d+\] | (events|candidates)\[\d+\]\.(share|head_error)
)""", re.X)


def name(place):
    return "".join(f"[{k}]" if type(k) is int else f".{k}" for k in place).lstrip(".")


def subject(row, place):
    """What a record is about: its host, its step and history, or the integers it starts with,
    such as step and host."""
    if isinstance(row, dict):
        return [row[k] for k in ("host", "at", "path") if k in row]
    if not isinstance(row, list):
        return []
    return [v for _, v in takewhile(lambda p: type(p[1]) is int and not fractions.fullmatch(name((*place, p[0]))),
                                    enumerate(row))]


def changes(old, new, place=()):
    """Each place where two results differ, with both values. A list of records is read up to
    the first pair about different things, since the numbers after it do not belong together."""
    if isinstance(old, dict) and isinstance(new, dict):
        if old.keys() != new.keys():
            yield (*place, "fields"), sorted(old.keys() - new.keys()), sorted(new.keys() - old.keys())
        for k in old:
            if k in new:
                yield from changes(old[k], new[k], (*place, k))
    elif isinstance(old, list) and isinstance(new, list):
        if len(old) != len(new):
            yield (*place, "length"), len(old), len(new)
        for i, (a, b) in enumerate(zip(old, new)):
            about, now = subject(a, (*place, i)), subject(b, (*place, i))
            if any(x != y for x, y in zip(about, now)):
                yield (*place, i), about, now
                return
            yield from changes(a, b, (*place, i))
    elif type(old) is not type(new) or old != new:
        yield place, old, new


def explain(old, new, arrives=lambda result: None):
    """Lines on how a rerun differs from its record. Only fractions are rounded, never a step,
    a count, text, a null or the makeup of a list. The function arrives finds the arrival that
    a study reads off the errors of a result. Other limits that a study puts on an error, such
    as that on the final one, are not checked here."""
    numbers, apart, other = [], [], []
    before, after = arrives(old), arrives(new)
    arrival = [(("arrival",), before, after)] if before != after else []
    for place, a, b in arrival + list(changes(old, new)):
        shown = f"{name(place)} {a} -> {b}"
        types = {type(a), type(b)}
        if not types <= {int, float} or types == {int} and not fractions.fullmatch(name(place)):
            other.append(shown)
            continue
        size = abs(a - b)/abs(a) if a else inf
        # The share of a candidate that was not chosen divides by an error that can be almost
        # zero. runs/e1-chain/compare.py sets the same shares apart. A chosen one never is.
        share = (len(place) == 4 and place[:2] == ("growth", "remaining") and place[3] == 2
                 or len(place) == 3 and place[0] == "candidates" and place[2] == "share")
        (apart if share and a < -1 and b < -1 else numbers).append((size, shown))
    largest, where = max(numbers, key=lambda n: n[0], default=(0, None))
    yield f"rounded numbers that differ: {len(numbers)}" + (
        f", at most by {largest:.2g} of the recorded size, at {where}" if numbers else "")
    if apart:
        yield (f"set apart, shares of unchosen candidates below -1 in both runs: {len(apart)}, "
               + ", ".join(f"{shown} (by {size:.2g})" for size, shown in apart))
    yield f"other changes: {len(other)}" + (", first " + ", ".join(other[:3]) if other else "")
    if other or not numbers + apart:
        yield "MORE THAN ROUNDED NUMBERS CHANGED"
    elif largest > rounding:
        yield f"ONLY ROUNDED NUMBERS CHANGED, but by more than {rounding:g}, which may not be rounding"
    else:
        yield "ROUNDING ONLY" + (", besides the numbers set apart" if apart else "")


def rerun(whole, label, old, new, arrives=lambda result: None):
    """Whether a rerun repeats its record, after printing so. The function whole gives the
    checksum of a result."""
    def plain(result):
        # The growth study's runner adds the host to what the learner printed. A result of a changed
        # world holds one of the time before it, with times of its own.
        return {k: recheck.settled(v) if isinstance(v, dict) and k == "before" else v for k, v in result.items() if k != "host_id"}

    def checksum(result):
        return whole(plain(result))

    def compared(result):
        # The fields that the checksum reads.
        return {k: v for k, v in plain(result).items() if checksum({k: v}) != checksum({})}

    same = checksum(new) == checksum(old)
    why = [] if same else explain(compared(old), compared(new), arrives)
    print("\n  ".join([f"{label} {new['processor_seconds']} {same}", *why]), flush=True)
    return same


def close(study, count, wrong, skipped, left, cells=0):
    """The closing count, and a refusal if an arm differs or none ran."""
    print(count - len(wrong), "of", count + skipped + cells, "recorded arms of", study, "repeat,",
          len(wrong), "differ,", skipped, "skipped", *(["on seeds", *sorted(left)] if left else []),
          *([f"and {cells} trained cells at 64 drawers skipped, which --cells reruns"] if cells else []))
    if wrong or not count:
        raise ValueError("MISMATCH replay " + ", ".join(wrong))


def begin(own, commit, keep=None):
    """Build the programs that a replay runs, print what runs and return their checksums."""
    return recheck.announce(sorted(own), commit, keep)


def finish(before, keep=None):
    """Refuse a replay whose programs changed meanwhile. Only here do its kept results become whole."""
    if any(hashlib.sha256(Path(p).read_bytes()).hexdigest() != own for p, own in before.items()):
        raise ValueError("MISMATCH a program changed during the replay")
    if keep:
        (keep / "unfinished.json").rename(keep / "replay.json")


def startup(quick=False, seeds=None):
    """Rerun runs/e1-startup, where one command makes a stream and runs every arm on it."""
    study = "e1-startup"
    whole = runpy.run_path("runs/e2/study.py")["checksum"]
    kept = runpy.run_path("runs/e1-clock/study.py")["arm"]
    development = json.loads(Path("runs", study, "settings.json").read_text())["development"]
    commit = recheck.head()
    records = {path: json.loads(data) for path, data in recheck.contents(recheck.committed(study, commit))}
    chosen = piece([((path.parent.name, r["seed"] in development), r["seed"]) for path, r in records.items()], quick, seeds)

    def run(job):
        path, old = job
        command = [chains, "--startup", "--seed", path.stem, *(["--flip"] if path.parent.name == "flip" else [])]
        if shlex.split(old["command"]) != command:
            raise ValueError(f"MISMATCH {path} program")
        new = json.loads(subprocess.check_output(command))
        arms = new.pop("arms")
        if [a["name"] for a in arms] != list(old["arms"]):
            raise ValueError(f"MISMATCH {path} arms")
        arms = {a["name"]: {k: v for k, v in kept(a).items() if k != "name"} for a in arms}
        # The runner adds these to what the learner printed.
        head = {k: v for k, v in old.items() if k not in ("arms", "commit", "settings_sha256", "command")}
        return [f"{path} {name}" for name, arm in arms.items()
                if not rerun(whole, f"{path} {name}", {**head, **old["arms"][name]}, {**new, **arm})]

    jobs = [(path, r) for path, r in records.items() if r["seed"] in chosen]
    rest = [r for r in records.values() if r["seed"] not in chosen]
    before = begin({chains}, commit)
    with ThreadPoolExecutor(max_workers=2) as pool:
        wrong = sum(pool.map(run, jobs), [])
    finish(before)
    close(study, sum(len(r["arms"]) for _, r in jobs), wrong, sum(len(r["arms"]) for r in rest), {r["seed"] for r in rest})


def replay(study, quick=False, seeds=None, cells=False, keep=None):
    if study == "e1-startup":
        return startup(quick, seeds)
    whole = runpy.run_path("runs/e2/study.py")["checksum"]
    arrival = runpy.run_path("runs/e2-climb/study.py")["arrival"]

    def run(job):
        path, record, pairs, n = job

        def arrives(result):
            # bin/e2.ml prints its arrivals. The studies read the others off the grid.
            return arrival(n, result["grid"]) if "grid" in result and result["failed"] is None else None

        result = json.loads(subprocess.check_output(record["command"], input=pairs))
        if whole(record["result"]) != record["checksum"]:
            raise ValueError(f"MISMATCH {path} edited")
        if keep:
            own = keep / path.relative_to("runs")
            own.parent.mkdir(parents=True, exist_ok=True)
            own.write_text(json.dumps(dict(command=record["command"], result=result)) + "\n")
        return None if rerun(whole, path, record["result"], result, arrives) else str(path)

    commit = recheck.head()
    files, folders = recheck.committed(study, commit), defaultdict(list)

    def read(paths):
        return [(p, json.loads(data)) for p, data in recheck.contents({p: files[p] for p in paths})]

    for path in files:
        # Without --replay this script checks the counts.
        if path.name not in ("stream.json", "count.json"):
            folders[path.parent].append(path)
    if not folders:
        raise recheck.NoAnswer(f"no arm of {study} in commit {commit}")
    for folder in folders:
        if folder / "stream.json" not in files:
            raise recheck.NoAnswer(f"{folder} has arms and no committed stream")
    # The reach study keeps its receipt at the top level.
    streams = {path: stream.get("result", stream) for path, stream in read(folder / "stream.json" for folder in folders)}
    chosen = piece([((path.parent.parent, stream["command"][2]), int(stream["command"][4])) for path, stream in streams.items()],
                   quick, seeds)
    count, skipped, left, slow, wrong, work = 0, 0, set(), 0, [], []
    for path, stream in streams.items():
        jobs = read(folders[path.parent])
        if not cells:
            every, jobs = jobs, [(p, r) for p, r in jobs if not trained_cell(r["command"])]
            slow += len(every) - len(jobs)
        seed = int(stream["command"][4])
        if seed not in chosen:
            skipped += len(jobs)
            left.add(seed)
            continue
        own = {stream["command"][0], *(r["command"][0] for _, r in jobs)}
        if own - set(programs):
            raise ValueError(f"MISMATCH {path.parent} program")
        # A whole study's results would take most of a gigabyte, so only their paths stay.
        work.append((path, stream, [p for p, _ in jobs], own))
    before = begin(set().union(*(own for *_, own in work)), commit, keep)
    for path, stream, paths, _ in work:
        jobs = read(paths)
        pairs = subprocess.check_output(stream["command"])
        if hashlib.sha256(pairs).hexdigest() != stream["sha256"]:
            raise ValueError(f"MISMATCH {path.parent} stream")
        with ThreadPoolExecutor(max_workers=2) as pool:
            wrong += filter(None, pool.map(run, [(*job, pairs, int(stream["command"][2])) for job in jobs]))
        count += len(jobs)
    finish(before, keep)
    close(study, count, wrong, skipped, left, slow)


def main(words=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--replay", choices=studies)
    part = parser.add_mutually_exclusive_group()
    part.add_argument("--quick", action="store_true", help="rerun only the first seed of each phase and size")
    part.add_argument("--seeds", type=int, nargs="+", help="rerun only these seeds")
    parser.add_argument("--cells", action="store_true", help="also rerun the trained cells at 64 drawers")
    parser.add_argument("--keep", type=Path, metavar="DIR", help="make this folder and leave each result there, for runs/recheck.py conclusions")
    args = parser.parse_args(words)
    if (args.quick or args.seeds) and not args.replay:
        parser.error("--quick and --seeds choose a piece of a --replay")
    if args.cells and args.replay not in ("e2/confirmation", "e2-fresh"):
        parser.error("--cells belongs to --replay e2/confirmation or e2-fresh")
    if args.keep and (args.replay in (None, "e1-startup") or args.keep.exists()):
        parser.error("--keep belongs to the --replay of a workshop study and takes a folder that is not there yet")
    if args.replay:
        try:
            replay(args.replay, args.quick, args.seeds, args.cells, args.keep)
        except recheck.NoAnswer as error:
            parser.exit(2, f"NO ANSWER {error}\n")
    else:
        jobs = inventory()
        if set(jobs) != {str(p.relative_to(root)) for phase in ("choose", "report") for p in (root / phase).iterdir()}:
            raise ValueError("MISMATCH streams")
        with ProcessPoolExecutor(max_workers=4) as pool:
            for name in pool.map(recount, jobs.items()):
                print(name, "agrees", flush=True)


if __name__ == "__main__":
    main()
