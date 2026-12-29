"""Check the grouping counts against their streams, or the older studies against this
code. By default no learner runs: rebuild every reporting stream's selections straight
from the definitions in docs/experiments.md and compare them with count.json. With
--replay and the name of one study, rerun each of its recorded arms and compare the
results without times, heap or host. With --quick or --seeds only a piece of the study
runs, and the closing count says how many arms it skipped. Only the whole study is evidence
that the records repeat, in one run or in pieces that share no seed and skip none.

Reads fixed records and writes nothing. Takes one of six folder names and seeds that the
study recorded, and refuses any other. A seed brings all its arms, in every phase and at
every size. A piece keeps no note of what ran before it. Runs only the generators and learners built in this checkout, and refuses a record that
names another program.
"""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from math import isclose, log
from pathlib import Path
import runpy
import struct
import subprocess

root = Path("runs/e2-grouping")
programs = ("_build/default/bin/e2.exe", "_build/default/bin/e2_recovery.exe")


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
    """The command behind each reporting count, by folder name."""
    study = runpy.run_path(str(root / "study.py"))
    winner = json.loads((root / "selection.json").read_text())["winner"]
    rules = dict.fromkeys(study["arms"](winner).values())
    return {f"{n}-{seed}": [study["exe"], str(n), str(seed), "32", *rules]
            for n, seeds in (study["report"] | study["count"]).items() for seed in seeds}


def recount(job):
    name, command = job
    folder = root / "report" / name
    record = json.loads((folder / "count.json").read_text())
    exe, n, seed, wait, *rules = command
    if record["command"] != command or list(record["result"]["waits"][wait]) != rules:
        raise ValueError(f"MISMATCH {folder} command")
    data = subprocess.check_output([exe, "--pairs", n, seed, wait])
    if hashlib.md5(data).hexdigest() != record["result"]["prefix_digest"]:
        raise ValueError(f"MISMATCH {folder} stream")
    pairs = [pair for pair, in struct.iter_unpack("<H", data)]
    for rule in rules:
        compare(rule, rebuild(pairs, int(n), rule), record["result"]["waits"][wait][rule])
    return name


def piece(commands, quick, seeds):
    """The seeds to rerun, from the generator command behind each stream. Quick takes the
    lowest seed of each phase and size."""
    recorded, lowest = set(), {}
    for path, (_, _, n, _, seed, _) in commands.items():
        phase, seed = path.parent.parent, int(seed)
        recorded.add(seed)
        lowest[phase, n] = min(seed, lowest.get((phase, n), seed))
    unknown = set(seeds or ()) - recorded
    if unknown:
        raise ValueError(f"MISMATCH no record on seeds {sorted(unknown)}")
    return set(lowest.values()) if quick else set(seeds or recorded)


def replay(study, quick=False, seeds=None):
    whole = runpy.run_path("runs/e2/study.py")["checksum"]

    def checksum(result):
        # The growth study's runner adds the host to what the learner printed.
        return whole({k: v for k, v in result.items() if k != "host_id"})

    def run(job):
        path, record, pairs = job
        result = json.loads(subprocess.check_output(record["command"], input=pairs))
        if whole(record["result"]) != record["checksum"]:
            raise ValueError(f"MISMATCH {path} edited")
        same = checksum(result) == checksum(record["result"])
        print(path, result["processor_seconds"], same, flush=True)
        return None if same else str(path)

    streams = {}
    for path in sorted(Path("runs", study).glob("**/stream.json")):
        # The reach study keeps its receipt at the top level.
        stream = json.loads(path.read_text())
        streams[path] = stream.get("result", stream)
    chosen = piece({path: stream["command"] for path, stream in streams.items()}, quick, seeds)
    count, skipped, left, wrong = 0, 0, set(), []
    for path, stream in streams.items():
        # Without --replay this script checks the counts.
        arms = [p for p in sorted(path.parent.glob("*.json")) if p != path and p.name != "count.json"]
        seed = int(stream["command"][4])
        if seed not in chosen:
            skipped += len(arms)
            left.add(seed)
            continue
        jobs = [(p, json.loads(p.read_text())) for p in arms]
        if {stream["command"][0], *(r["command"][0] for _, r in jobs)} - set(programs):
            raise ValueError(f"MISMATCH {path.parent} program")
        pairs = subprocess.check_output(stream["command"])
        if hashlib.sha256(pairs).hexdigest() != stream["sha256"]:
            raise ValueError(f"MISMATCH {path.parent} stream")
        with ThreadPoolExecutor(max_workers=2) as pool:
            wrong += filter(None, pool.map(run, [(*job, pairs) for job in jobs]))
        count += len(jobs)
    print(count - len(wrong), "of", count + skipped, "recorded arms of", study, "repeat,",
          len(wrong), "differ,", skipped, "skipped", *(["on seeds", *sorted(left)] if left else []))
    if wrong or not count:
        raise ValueError("MISMATCH replay " + ", ".join(wrong))


def main(words=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--replay", choices=["e2-recovery", "e2-climb", "e2-grouping", "e2-reach", "e2-found", "e2-heads"])
    part = parser.add_mutually_exclusive_group()
    part.add_argument("--quick", action="store_true", help="rerun only the first seed of each phase and size")
    part.add_argument("--seeds", type=int, nargs="+", help="rerun only these seeds")
    args = parser.parse_args(words)
    if (args.quick or args.seeds) and not args.replay:
        parser.error("--quick and --seeds choose a piece of a --replay")
    if args.replay:
        replay(args.replay, args.quick, args.seeds)
    else:
        jobs = inventory()
        if set(jobs) != {p.name for p in (root / "report").iterdir()}:
            raise ValueError("MISMATCH reporting streams")
        with ThreadPoolExecutor(max_workers=2) as pool:
            for name in pool.map(recount, jobs.items()):
                print(name, "agrees", flush=True)


if __name__ == "__main__":
    main()
