"""Write the tables and the verdicts of the fresh series from its records. No learner runs.

Read the fixed records of one phase, the settings and the E2 pins. Write fixed paths in
runs/e2-fresh only, under the rules at the head of study.py. The only argument is the phase.
Nothing is written unless every run of the phase is there, whole, with the command that
settings.json gives it, on one stream a seed and from one program. For the series settings.json
must also have been the same at every record's commit as it is now, so that no rule is written
after its runs. The trial seeds get a table and no verdict.
"""
import argparse
from collections import defaultdict
import csv
from math import log
from statistics import mean
import subprocess

import study

found, e2, layout = study.found, study.e2, study.found.layout
rule, pins = study.settings["rule"], found.climb.pins
grids = dict(T="T", fine="fine")
kinds = ("convention", "sticking", "coin")
item_arms = ("supplied", "found-half", "found-wide")
weights = ("head_weights", "head_reserved", "head_auxiliary", "source_weights", "source_reserved", "source_auxiliary",
           "test_initial", "test_weights", "head_updates", "source_updates", "test_fits")
machine = ("processor_seconds", "steps_per_second", "peak_heap_bytes")
growth = ("asked", "refused", "asking_hosts", "refused_hosts", "full_at", "full_checks", "refusing_checks")
comparisons = [("found-half", "supplied"), ("found-wide", "supplied"),
               *((cell, other) for cell in study.cells for other in item_arms)]


def frozen(commits):
    """Refuse a rule, arm or seed that was not in force when a run was made."""
    path = study.root / "settings.json"
    for commit in commits:
        then = subprocess.run(["git", "show", f"{commit}:{path}"], capture_output=True).stdout
        if then != path.read_bytes():
            raise ValueError(f"MISMATCH settings at {commit}")


def collect(phase):
    """The result of every full-length run by size, seed and arm, after checking them all, and
    the commits they ran at. The check makes the streams again. Here a shortened trial run is
    only held against its own digest."""
    expected, programs, commits, out = study.jobs(phase), set(), set(), {}
    names = defaultdict(lambda: {"stream.json"})
    for n, seed, arm, _ in expected:
        names[n, seed].add(f"{arm}.json")
    there = {p.name for p in (study.root / phase).iterdir()}
    if there != {f"{n}-{seed}" for n, seed in names}:
        raise ValueError("MISMATCH streams")
    for (n, seed), own in names.items():
        if {p.name for p in study.folder(phase, n, seed).iterdir()} != own:
            raise ValueError(f"MISMATCH runs of {n}-{seed}")
    streams = {}
    for key in names:
        record = study.load(study.folder(phase, *key) / "stream.json")
        if record is None or not study.matches(record, record["program"], study.generator(*key), record["sha256"]):
            raise ValueError(f"MISMATCH stream {key}")
        programs.add(record["program"])
        streams[key] = record["sha256"]
    for n, seed, arm, steps in expected:
        record = study.load(study.folder(phase, n, seed) / f"{arm}.json")
        whole = steps == 65536*n
        if record is None or not study.matches(record, record["program"], study.command(n, seed, arm, steps),
                                               streams[n, seed] if whole else record["sha256"]):
            raise ValueError(f"MISMATCH record {n}-{seed} {arm}")
        programs.add(record["program"])
        commits.add(record["commit"])
        if whole:
            out[n, seed, arm] = record["result"]
    if len(programs) != 1:
        raise ValueError("MISMATCH programs")
    return out, commits


def seed_row(n, seed, arm, r, items, causes):
    out = dict(drawers=n, seed=seed, arm=arm, failed_at=r["failed"], T=r["T"], fine=r["fine"])
    if r["failed"] is not None:
        return out
    parts = [kind for kind, _ in layout["layout"](n, 4)]
    out.update(D=r["final"][1], below=int(r["final"][1] < pins[n]), second_half=r["selection"])
    out.update((kind, mean(d for d, k in zip(r["final"][6], parts, strict=True) if k == kind)) for kind in kinds)
    out.update((k, r[k]) for k in (*weights, *machine))
    if arm not in item_arms:
        return out
    g, firsts = r["growth"], [c["admitted"] for c in causes]
    copies = {kind: sum(v["copy"] for v in items if v["kind"] == kind) for kind in kinds[:2]}
    out.update(items=len(items), coin_items=sum(v["kind"] == "coin" for v in items), copies=sum(copies.values()),
               convention_copies=copies["convention"], sticking_copies=copies["sticking"])
    for kind in kinds[:2]:
        out[f"{kind}_covered"] = sum(c["kind"] == kind and c["items"] > 0 for c in causes)
    out.update(covered=sum(c["items"] > 0 for c in causes), missed=sum(c["items"] == 0 for c in causes),
               all_covered_at=None if None in firsts else max(firsts),
               unlooked=sum(v["looked"] is None for v in items), pulls_missed=sum(v["missed"] or 0 for v in items),
               pulls_added=sum(v["extra"] or 0 for v in items))
    if arm != "supplied":
        out.update(zip(growth, (g["asked"], g["refused"], sum(map(bool, g["requests_by_host"])),
                                sum(map(bool, g["refusals_by_host"])), g["first_full"], g["full_checks"], g["refusing_checks"]),
                       strict=True))
    return out


def summarise(rows):
    """One arm at one size. Failed runs count in the arrivals and leave every mean blank, since
    a mean of the survivors could make an unstable arm look good."""
    first = rows[0]
    done = [r for r in rows if r["failed_at"] is None]
    out = dict(drawers=first["drawers"], arm=first["arm"], seeds=len(rows), failed=len(rows) - len(done))
    for name, grid in grids.items():
        times = [r[grid] for r in rows if r[grid] is not None]
        out.update(zip((f"{name}_arrivals", f"{name}_low", f"{name}_median", f"{name}_high"),
                       (len(times), *layout["spread"](times)), strict=True))
        out.update(zip((f"{name}_log_low", f"{name}_log_median", f"{name}_log_high"),
                       layout["spread"]([log(t) for t in times]), strict=True))
    if out["failed"]:
        return out
    out.update(below=sum(r["below"] for r in rows), D_min=min(r["D"] for r in rows), D_max=max(r["D"] for r in rows))
    if "items" in first:
        out.update(items_min=min(r["items"] for r in rows), items_max=max(r["items"] for r in rows),
                   seeds_all_covered=sum(r["missed"] == 0 for r in rows))
    if "refused" in first:
        out.update(seeds_full=sum(r["full_at"] is not None for r in rows), seeds_refusing=sum(r["refused"] > 0 for r in rows))
    for k in first:
        if k not in ("drawers", "seed", "arm", "failed_at", "below", *grids.values(), "all_covered_at", "full_at"):
            out[k] = mean(r[k] for r in rows)
    return out


def ratio_rows(n, rows):
    """How long one arm takes beside another on the same streams. Medians are each arm's own."""
    for arm, other in comparisons:
        for name, grid in grids.items():
            a, b = ({r["seed"]: r[grid] for r in rows if r["arm"] == own and r[grid] is not None} for own in (arm, other))
            medians, joint, low, middle, high = layout["ratio"](a, b)
            yield dict(drawers=n, grid=name, arm=arm, against=other, arrivals=len(a), against_arrivals=len(b),
                       ratio_of_medians=medians, joint=joint, low=low, median=middle, high=high,
                       within_twice=sum(a[s] <= rule["factor"]*b[s] for s in a.keys() & b.keys()))


def decide(arrivals, medians):
    """The rule of settings.json at one size, from the doubling grid alone."""
    def most(arm):
        return arrivals[arm] > rule["most"]

    def most_miss(arm):
        return rule["seeds"] - arrivals[arm] > rule["most"]

    def in_time(arm):
        return medians[arm] <= rule["factor"]*medians["supplied"]

    if most("supplied"):
        keeping = "fails" if any(most(c) and in_time(c) for c in study.cells) else "holds"
    elif most_miss("supplied") and any(map(most, study.cells)):
        keeping = "fails"
    else:
        keeping = "no verdict"
    out = dict(keeping=keeping)
    for arm, name in rule["limits"].items():
        if not most("supplied"):
            out[name] = "undecided"
        elif most_miss(arm) or not in_time(arm):
            out[name] = "fails"
        else:
            out[name] = "holds" if most(arm) else "no verdict"
    return out


def verdict(table):
    out = {}
    for n in study.sizes:
        own = {s["arm"]: s for s in table if s["drawers"] == n}
        if any(own[arm]["seeds"] != rule["seeds"] for arm in study.arms):
            raise ValueError("MISMATCH number of seeds")
        arrivals, medians = ({arm: own[arm][k] for arm in study.arms} for k in ("T_arrivals", "T_median"))
        out[str(n)] = dict(decide(arrivals, medians), arrivals=arrivals, medians=medians)
    return out


def write(name, rows):
    fields = dict.fromkeys(k for r in rows for k in r)
    with e2["output"](study.root / name) as f:
        writer = csv.DictWriter(f, fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def build(runs):
    """Every table from the results of whole runs."""
    items, causes, rows, table = [], [], [], []
    for n in study.sizes:
        for arm in study.arms:
            group = []
            for seed, r in ((s, r) for (m, s, a), r in runs.items() if (m, a) == (n, arm)):
                done = arm in item_arms and r["failed"] is None
                own = found.item_rows(n, seed, arm, r) if done else []
                parts = found.cause_rows(n, seed, arm, r, own) if done else []
                group.append(seed_row(n, seed, arm, r, own, parts))
                items += own
                causes += parts
            group.sort(key=lambda r: r["seed"])
            rows += group
            if group:
                table.append(summarise(group))
    ratios = [row for n in study.sizes for row in ratio_rows(n, [r for r in rows if r["drawers"] == n])]
    order = {arm: i for i, arm in enumerate(study.arms)}
    for own in (items, causes):
        own.sort(key=lambda r: (r["drawers"], order[r["arm"]], r["seed"]))
    return dict(items=items, causes=causes, seeds=rows, table=table, ratios=ratios)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=["trial", "series"], default="series")
    phase = parser.parse_args().phase
    study.check_commands()
    study.seeds(phase)
    runs, commits = collect(phase)
    if phase == "series":
        frozen(commits)
    out = build(runs)
    judged = verdict(out["table"]) if phase == "series" else None
    for name, rows in out.items():
        write(f"{'trial-' if phase == 'trial' else ''}{name}.csv", rows)
    if judged:
        study.save(study.root / "verdict.json", judged)
        print(judged, flush=True)


if __name__ == "__main__":
    main()
