"""Is it the shrinking step of the heads that holds the learner with early items back, and does another
way to shrink cure it? The step alone at 256 drawers, and only if that is the cause, two rules for a
learner. This script only runs learners and saves what they print. tables.py makes the tables and
applies the rules of settings.json.

Read structured settings, the E2 pins, JSON records and packed pairs. In a clean and exclusive
checkout write fixed paths in runs/e2-shrink only, under the rules for files and records at the
head of runs/e2-fresh/study.py, whose functions do the writing. A whole record that does not match
its command, stream or program is refused and never overwritten. One cut short by an interruption
runs again. No path arguments.

A command is a recorded one with one word more, but for the trial, whose heads start again at a
look. No run is kept whose items differ from those of the recorded run that it changes. The trial has no
such run at 256, so tables.py holds its arms against each other. rules.json
has the numbers of the two rules. It is written after the trial and before the first run of a rule.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess

import rule

spec = importlib.util.spec_from_file_location("constant", "runs/e2-constant/study.py")
constant = importlib.util.module_from_spec(spec)
spec.loader.exec_module(constant)
search, fresh, centre, small, big = constant.search, constant.fresh, constant.centre, constant.small, constant.big
root = fresh.directory(Path("runs/e2-shrink"))
settings = json.loads((root / "settings.json").read_text())
rules = json.loads((root / "rules.json").read_text()) if (root / "rules.json").exists() else None
seeds, pulls = settings["seeds"], {int(n): steps for n, steps in settings["pulls"].items()}
trial, kinds, sizes = tuple(settings["trial"]["arms"]), ("hold", "length"), (big, *reversed(small))
if (seeds, pulls) != (constant.seeds, constant.pulls):
    raise ValueError("MISMATCH seeds or lengths")


def recorded(n, seed, arm):
    """The recorded runs: `waiting` at its own length, which is twice the usual one at 256, and those with a constant."""
    return search.saved(n, seed, *constant.recorded, search.pulls[n]) if arm == "waiting" else constant.saved(n, seed, arm)


def copied(seed):
    """The pulls at which the recorded learner admitted items."""
    return sorted({at for at, *_ in recorded(big, seed, "waiting")["growth"]["events"] if at <= pulls[big]})


def command(phase, n, seed, arm):
    if phase == "cause":
        return [*constant.command(n, seed, "own-constant"), "restarts=" + ",".join(map(str, copied(seed)))]
    if phase == "trial":
        own = centre.command(n, seed, "supplied", "centred", pulls[n])
        if own.count("heads=restart") != 1:
            raise ValueError("MISMATCH words of the handed items")
        return [*("heads=look" if word == "heads=restart" else word for word in own), *settings["trial"]["arms"][arm]]
    return [*constant.command(n, seed, "constant"), *rules["forms"][arm]["words"]]


def path(phase, n, seed, arm):
    return root / f"{n}-{seed}" / f"{'trial-' if phase == 'trial' else ''}{arm}.json"


def saved(phase, n, seed, arm):
    """The result of a run, or None if there is no whole record."""
    where = path(phase, n, seed, arm)
    record = fresh.load(where)
    if record is None:
        return None
    if phase == "rules" and rules is None:
        raise ValueError(f"MISMATCH {where} without rules.json")
    if not fresh.matches(record, record["program"], command(phase, n, seed, arm), record["sha256"]):
        raise ValueError(f"MISMATCH record {where}")
    return record["result"]


def jobs(phase):
    """Every run of a phase as phase, size, seed and arm, the longest first."""
    if phase == "cause":
        return [(phase, big, seed, "restarted") for seed in seeds]
    return [(phase, n, seed, arm) for n in sizes for arm in (trial if phase == "trial" else kinds) for seed in seeds]


def figures(n, seed, r):
    """What the rules for the cause and for the trial read."""
    at = settings["cause"]["check"]
    return dict(seed=seed, T=r["T"], fine=r["fine"], D=r["final"][1], second_half=r["selection"],
                check_D=next(b[1] for b in r["blocks"] if b[0] == at) if n == big else None)


def cause():
    """What the runs of the step alone say, or None if one is missing."""
    new = {seed: saved("cause", big, seed, "restarted") for seed in seeds}
    if None in new.values():
        return None
    return rule.cause(settings["cause"], *([figures(big, seed, r) for seed, r in own.items()] for own in (new, {s: recorded(big, s, "waiting") for s in seeds})))


def numbers():
    """The number of each rule by the trial, or None if a run of it is missing."""
    rows = {arm: {n: [(seed, saved("trial", n, seed, arm)) for seed in seeds] for n in pulls} for arm in trial}
    if any(r is None for own in rows.values() for runs in own.values() for _, r in runs):
        return None
    rows = {arm: {n: [figures(n, seed, r) for seed, r in runs] for n, runs in own.items()} for arm, own in rows.items()}
    return {kind: rule.number(settings["trial"], kind, rows) for kind in kinds}


def owed(phase):
    """Why a phase may not run, or None if it may."""
    if phase == "cause":
        return None
    said = cause()
    if said is None or said["says"] != "holds":
        return "the runs of the step alone have not shown that it is the cause"
    if phase == "trial":
        return None
    chosen = numbers()
    if chosen is None or rules is None:
        return "the trial or rules.json is missing"
    if {kind: rules["forms"][kind]["words"] for kind in kinds} != {kind: [f"shrink={kind}:{v['number']}"] for kind, v in chosen.items()}:
        return "rules.json has other numbers than the trial"
    return None


def same_items(phase, seed, n, result):
    """Refuse a run whose items are not those of the recorded run that it changes. With the step
    alone, everything must also be the same until the first start that is not the run's own."""
    if phase == "trial":
        return
    old = recorded(n, seed, "own-constant" if phase == "cause" else "constant")
    if centre.made(old) != centre.made(result) or old["waiting_counters"] != result["waiting_counters"]:
        raise ValueError(f"MISMATCH the items of {phase} {n}-{seed}")
    if phase == "cause":
        first = min(set(copied(seed)) - {e[0] for e in old["growth"]["events"]})
        for k in ("blocks", "after"):
            a, b = ([v for v in r[k] if v[0] + centre.block <= first] for r in (old, result))
            if a != b:
                raise ValueError(f"MISMATCH the errors of {n}-{seed} before the first added start")


def work(job, made_by):
    phase, n, seed, _ = job
    data = search.first(search.stream(n, seed), n, seed, pulls[n])
    sha, md5 = hashlib.sha256(data).hexdigest(), hashlib.md5(data).hexdigest()

    def valid(result):
        search.acceptable(result, md5, pulls[n])
        same_items(phase, seed, n, result)

    own = command(*job)
    fresh.directory(path(*job).parent)
    result, new = fresh.keep("series", path(*job), made_by, own, sha, lambda: fresh.learn(own, data), valid)
    print(*job, f"finer {result['fine']} final {result['final'][1]:.6f} seconds", round(result["processor_seconds"]), "new" if new else "kept", flush=True)
    return result["processor_seconds"] if new else 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=list(settings["phases"]), required=True)
    parser.add_argument("--workers", type=int, choices=(1, 2, 3, 4), default=3)
    parser.add_argument("--drawers", type=int, nargs="+", choices=sizes, default=sizes)
    parser.add_argument("--arms", nargs="+", choices=("restarted", *trial, *kinds))
    parser.add_argument("--seeds", type=int, nargs="+", choices=seeds, default=seeds)
    args = parser.parse_args()
    if fresh.git("status", "--porcelain"):
        parser.error("commit everything first, the records of the last piece too")
    why = owed(args.phase)
    if why:
        parser.error(f"{args.phase} does not run: {why}")
    fresh.commit, made_by = fresh.git("rev-parse", "HEAD"), fresh.program()
    fresh.compiler = subprocess.check_output(["ocamlc", "-version"], text=True).strip()
    own = [job for job in jobs(args.phase) if job[1] in args.drawers and job[2] in args.seeds and (args.arms is None or job[3] in args.arms)]
    fresh.queue(sorted({job[1:3] for job in own}), args.workers, lambda key: centre.receipts(root, *key, made_by))
    spent = fresh.queue(own, args.workers, lambda job: work(job, made_by))
    print(f"{len(own)} runs whole, {sum(map(bool, spent))} new, {sum(spent)/3600:.2f} core-hours, program {made_by}", flush=True)


if __name__ == "__main__":
    main()
