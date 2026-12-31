"""Write the tables and the verdict of runs/e2-shrink from its records and those of runs/e2-search and
runs/e2-constant. No learner runs.

Read the fixed records that study.py names and write fixed paths in runs/e2-shrink only, under the
rules at the head of study.py. A phase counts when all its runs are there. A phase with only some of
its runs stops the script before it writes anything, and so does a record from a commit at which the
rules were others. A study that ends after the step alone is whole.

seeds.csv has a row for each run and for the recorded runs beside it, with the columns of
runs/e2-search/seeds.csv. At 256 drawers `waiting` is cut at the usual length, so its figures of the
end are blank. trial.csv has a row for each run of the trial. curves.csv has the mean errors over the
seeds at each check of the finer grid. `rates` in it is the sum of the rates scheduled for a head of
average labels since its sticking drawer had an item to read, as in runs/e2-constant/tables.py,
with the added starts and the hold. It is blank for `length`, whose step depends on the length of
the input, which no record has. starts.csv says how often the heads started again in the runs of
the step alone. verdict.json is what the rules say.
"""
import csv
import importlib.util
import json
from math import log
from pathlib import Path
from statistics import mean
import subprocess
import sys

import rule
import study

# The tables of e2-constant import the study and the rule beside them under the names used here.
theirs = importlib.util.spec_from_file_location("rule", "runs/e2-constant/rule.py")
sys.modules.update(study=study.constant, rule=importlib.util.module_from_spec(theirs))
theirs.loader.exec_module(sys.modules["rule"])
spec = importlib.util.spec_from_file_location("constant_tables", "runs/e2-constant/tables.py")
constant = importlib.util.module_from_spec(spec)
spec.loader.exec_module(constant)
sys.modules.update(study=study, rule=rule)
search, fresh, seeds, settings, block, big = constant.search, study.fresh, study.seeds, study.settings, study.centre.block, study.big
decisive = tuple(f"runs/{name}" for name in ("e2-shrink/settings.json", "e2-shrink/rule.py", "e2-constant/rule.py", "e2-search/rule.py"))


def frozen(phase, jobs):
    """Refuse a rule that was not in force when a run was made."""
    paths = decisive if phase != "rules" else (*decisive, "runs/e2-shrink/rules.json")
    for commit in {fresh.load(study.path(*job))["commit"] for job in jobs}:
        for path in paths:
            if subprocess.run(["git", "show", f"{commit}:{path}"], capture_output=True).stdout != Path(path).read_bytes():
                raise ValueError(f"MISMATCH {path} at {commit}")


def whole(phase):
    """Whether the runs of a phase are there. Some of them alone are a mistake."""
    jobs = study.jobs(phase)
    there = [job for job in jobs if study.saved(*job) is not None]
    if there and len(there) < len(jobs):
        raise ValueError(f"MISMATCH {len(there)} of {len(jobs)} runs of {phase}, so the tables stay as they are")
    if there:
        if study.owed(phase):
            raise ValueError(f"MISMATCH runs of {phase}: {study.owed(phase)}")
        frozen(phase, jobs)
    return bool(there)


def collect(done):
    """The results by size, arm and seed, the recorded ones first."""
    step, rules = ["own-constant", "restarted"], ["constant", *study.kinds]
    arms = {n: ["waiting", *(step if n == big else []), *(rules if "rules" in done else [])] for n in study.pulls if n == big or "rules" in done}
    phase = {"restarted": "cause", **dict.fromkeys(study.kinds, "rules")}
    out = {(n, arm, seed): study.saved(phase[arm], n, seed, arm) if arm in phase else study.recorded(n, seed, arm)
           for n in arms for arm in arms[n] for seed in seeds}
    if None in out.values():
        raise ValueError(f"MISMATCH no whole record of {[key for key, r in out.items() if r is None]}")
    return out


def rates(n, r, at, added=(), hold=0):
    """The mean over the sticking drawers whose item can be read by then of the rates since, None without one.
    `hold` is the number of labels for each item for which a head keeps its full rate."""
    owner, kinds, ready = fresh.found.owners(n), [kind for kind, _ in constant.search.centre.layout(n, 4)], {}
    for v in r["items"]:
        cause = owner[v["host"]]
        if v["looked"] is not None and v["looked"] < at and kinds[cause] == "sticking":
            ready[cause] = min(v["looked"], ready.get(cause, at))
    born = [e[0] for e in r["growth"]["events"]]
    starts = sorted({0, *(t for t in (*born, *added) if t < at)})

    def learned(start, now):
        """The rates from a start to a pull."""
        labels, kept = (now - start)/(2*n), hold*sum(t <= start for t in born)
        return .1*min(labels, kept) + 100*log(1 + max(0, labels - kept)/1000)

    return mean(sum(learned(a, b) - learned(a, max(since, a)) for a, b in zip(starts, [*starts[1:], at]) if b > since) for since in ready.values()) if ready else None


def curves(results):
    for n, arm in dict.fromkeys(key[:2] for key in results):
        runs = {seed: results[n, arm, seed] for seed in seeds}
        hold = int(study.rules["forms"]["hold"]["words"][0].split(":")[1]) if arm == "hold" else 0
        for at in [b[0] for b in runs[seeds[0]]["blocks"] if b[0] + block <= study.pulls[n]]:
            own = [next(b for b in r["blocks"] if b[0] == at) for r in runs.values()]
            kinds = [search.centre.by_kind(n, b) for b in own]
            learned = [None if arm == "length" else rates(n, r, at, study.copied(seed) if arm == "restarted" else (), hold) for seed, r in runs.items()]
            yield dict(drawers=n, form=arm, check=at, streams=len(runs), D=mean(b[1] for b in own), **{k: mean(v[k] for v in kinds) for k in kinds[0]},
                       rates=None if None in learned else mean(learned))


def starts():
    """The starts in the runs of the step alone: those of the run's own items, the copied ones and both together."""
    for seed in seeds:
        own, others = {e[0] for e in study.saved("cause", big, seed, "restarted")["growth"]["events"]}, set(study.copied(seed))
        yield dict(seed=seed, own=len(own), copied=len(others), shared=len(own & others), all=len(own | others), last_own=max(own), last_copied=max(others))


def trial():
    """A row for each run of the trial. No rule for the heads may change the handed items."""
    for n in study.pulls:
        for arm in study.trial:
            for seed in seeds:
                r, last = study.saved("trial", n, seed, arm), study.settings["cause"]["check"]*n//big
                if study.centre.made(r) != study.centre.made(study.saved("trial", n, seed, "none")):
                    raise ValueError(f"MISMATCH the handed items of {arm} on {n}-{seed}")
                b = next(b for b in r["blocks"] if b[0] == last)
                yield dict(drawers=n, seed=seed, arm=arm, T=r["T"], fine=r["fine"], check=last, check_D=b[1], **search.centre.by_kind(n, b),
                           D=r["final"][1], second_half=r["selection"], processor_seconds=r["processor_seconds"])


def verdict(done, rows):
    out = dict(cause=study.cause(), numbers=None, forms=None, choice=None)
    if "trial" in done:
        out["numbers"] = study.numbers()
    if "rules" in done:
        own = {arm: {n: [rows[n, arm, seed] for seed in seeds] for n in study.pulls} for arm in ("waiting", *study.kinds)}
        out["forms"] = {}
        for kind in study.kinds:
            sizes = {str(n): rule.judge(settings["learner"], n, own[kind][n], own["waiting"][n]) for n in study.pulls}
            out["forms"][kind] = dict(yes=all(v["yes"] for v in sizes.values()), **sizes)
        out["choice"] = rule.winner({kind: own[kind][big] for kind in study.kinds}, [kind for kind, v in out["forms"].items() if v["yes"]])
    return out


def write(name, own):
    with fresh.e2["output"](study.root / f"{name}.csv") as f:
        out = csv.DictWriter(f, list(own[0]), lineterminator="\n")
        out.writeheader()
        out.writerows(own)
    print(name, len(own), flush=True)


def main():
    done = [phase for phase in settings["phases"] if whole(phase)]
    if "cause" not in done:
        raise ValueError("MISMATCH no runs of the step alone")
    results = collect(done)
    rows = {key: search.row(key[0], key[2], study.constant.recorded[0], key[1], r, study.pulls[key[0]]) for key, r in results.items()}
    tables = dict(seeds=list(rows.values()), curves=list(curves(results)), starts=list(starts()), **(dict(trial=list(trial())) if "trial" in done else {}))
    said = verdict(done, rows)
    for name, own in tables.items():
        write(name, own)
    fresh.save(study.root / "verdict.json", said)
    print(json.dumps(said, indent=1))
    if said["cause"]["says"] == "holds" and "rules" not in done:
        print("NOT WHOLE: the explanation holds, so the trial and the rules are still owed")


if __name__ == "__main__":
    main()
