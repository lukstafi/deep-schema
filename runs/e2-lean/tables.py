"""Write the tables and the verdict of runs/e2-lean from its records. No learner runs.

Read the fixed records of the series, the settings and the E2 pins. Write fixed paths in
runs/e2-lean only, under the rules at the head of study.py. No arguments. Nothing is written
unless all ninety runs are there, whole, each with its command, on one stream a seed and from the
program that repeated the records of runs/e2-pair. The files that decide must also have been the
same at every record's commit as they are now.

The columns and the rule for Q3 are those of runs/e2-change/tables.py. rule.py gives the answers.
"""
from collections import defaultdict
import csv
from pathlib import Path
import subprocess
import sys

import rule
import study

# The tables of e2-change import the study beside them under the name that this folder's has here.
sys.modules["study"] = study.change
q3 = study.module("change_tables", "runs/e2-change/tables.py")
sys.modules["study"] = study
arms, n = study.arms, study.n
against = {"lean-kept": ("lean-fresh", "lean-weeded"), "lean-weeded": ("lean-fresh",), "lean-fresh": ()}
# They look up the arms and what each is set beside by these names.
q3.arms, q3.others = arms, against.__getitem__
decisive = (*(str(study.root / name) for name in ("settings.json", "rule.py", "study.py")), "runs/e2-change/tables.py", "runs/e2-change/settings.json")


def frozen(commits):
    """Refuse a rule, an arm, a seed or a runner that was not in force when a run was made."""
    for commit in commits:
        for path in decisive:
            if subprocess.run(["git", "show", f"{commit}:{path}"], capture_output=True).stdout != Path(path).read_bytes():
                raise ValueError(f"MISMATCH {path} at {commit}")


def collect():
    """Every result by seed and arm after checking them all, and the commits they ran at."""
    seeds, commits, programs, out = study.seeds("series"), set(), set(), {}
    if {p.name for p in (study.root / "series").iterdir()} != {f"{n}-{seed}" for seed in seeds}:
        raise ValueError("MISMATCH streams")
    for seed in seeds:
        folder = study.path("series", seed, "stream").parent
        if {p.name for p in folder.iterdir()} != {f"{name}.json" for name in ("stream", *arms)}:
            raise ValueError(f"MISMATCH runs of {seed}")
        made = study.fresh.load(folder / "stream.json")
        for name, command in (("stream", study.change.generator(n, seed)), *((arm, study.command(seed, arm)) for arm in arms)):
            record = study.fresh.load(folder / f"{name}.json")
            if record is None or not study.fresh.matches(record, record["program"], command, made["sha256"]) or (
                    record["result"]["places"] != made["result"]["places"]):
                raise ValueError(f"MISMATCH record {seed} {name}")
            programs.add(record["program"])
            commits.add(record["commit"])
            if name != "stream":
                out[seed, name] = record["result"]
    if len(programs) != 1:
        raise ValueError("MISMATCH programs")
    study.replayed(*programs)
    return out, commits


def verdict(rows):
    """The rule on the times of each arm by seed. A failed run has none, so it is a miss."""
    earlier, later = defaultdict(dict), defaultdict(dict)
    for r in rows:
        later[r["arm"]][r["seed"]] = r["fine"]
        earlier[r["arm"]][r["seed"]] = r["before_fine"]
    if any(len(later[arm]) != q3.rule["seeds"] for arm in arms):
        raise ValueError("MISMATCH number of seeds")
    judged = q3.recovers(earlier["lean-kept"]) == "yes"
    out = dict(judged=judged, failed=[f"{r['arm']} on {r['seed']}" for r in rows if r["failed_at"] is not None],
               arms={arm: dict(recovers=q3.recovers(later[arm])) for arm in arms if judged or not against[arm]})
    # Without the gate the arms that go on get no verdict at all, as in runs/e2-change.
    for arm, own in out["arms"].items():
        if against[arm]:
            own["against"] = {other: q3.against(later[arm], later[other]) for other in against[arm]}
            own["as_well"] = q3.enough(own["recovers"], own["against"]["lean-fresh"])
    first = second = "undecided"
    if judged:
        kept, weeded = out["arms"]["lean-kept"], out["arms"]["lean-weeded"]
        first, second = rule.answers(kept["as_well"], weeded["as_well"], kept["against"]["lean-weeded"])
    says = study.settings["says"]
    return dict(out, first=first, second=second, exit_test="met" if rule.met(first, second) else "not met",
                says=f"{says['first'][first]} {says['second'][second]}")


def build(runs):
    rows = [q3.seed_row(n, seed, arm, runs[seed, arm]) for arm in arms for seed in sorted({seed for seed, _ in runs})]
    return dict(seeds=rows, table=[q3.summarise([r for r in rows if r["arm"] == arm]) for arm in arms], pairs=list(q3.pair_rows(n, rows)))


def write(name, rows):
    fields = dict.fromkeys(k for r in rows for k in r)
    with study.fresh.e2["output"](study.root / f"{name}.csv") as f:
        writer = csv.DictWriter(f, fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main():
    study.check_commands()
    runs, commits = collect()
    frozen(commits)
    out = build(runs)
    judged = verdict(out["seeds"])
    for name, rows in out.items():
        write(name, rows)
    study.fresh.save(study.root / "verdict.json", judged)
    print(judged["says"], judged["arms"], "exit test", judged["exit_test"], flush=True)


if __name__ == "__main__":
    main()
