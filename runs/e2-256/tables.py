"""Write the tables and the verdict of runs/e2-256 from the records of the series. No learner runs.

Read the fixed records that study.py names and write fixed paths in runs/e2-256 only, under the
rules at the head of study.py. Nothing is written unless all forty runs are there, whole, with the
commands of settings.json, on one stream a seed and from one program. settings.json, rule.py and
study.py must be what they were at every record's commit. A later change to this file or to
check.py is named in verdict.json.

seeds.csv has a row for each run. table.csv sums each of its figures up for a source, over the
streams that have it, and leaves the mean out where a learner failed. ratios.csv sets found items
beside the handed ones. deadline.csv shows a found run at twice the handed items' median.
"""
import csv
import importlib.util
from math import log2
from statistics import mean, median
import subprocess
import sys

from rule import judge
import study

# The tables of e2-centre import the study beside them under the name that this folder's has here.
sys.modules["study"] = study.centre
spec = importlib.util.spec_from_file_location("centre_tables", "runs/e2-centre/tables.py")
centre_tables = importlib.util.module_from_spec(spec)
spec.loader.exec_module(centre_tables)
sys.modules["study"] = study
fresh, n, rule = study.fresh, study.n, study.settings["rule"]
grids, found, handed = tuple(study.settings["grids"]), tuple(rule["limits"]), "supplied"
kinds, layout = centre_tables.kinds, centre_tables.layout
causes = n//8 + n//4
machine = ("processor_seconds", "steps_per_second", "peak_heap_bytes")


def then(commit, name):
    return subprocess.run(["git", "show", f"{commit}:{study.root / name}"], capture_output=True).stdout


def frozen(commits):
    """Refuse a rule, command or runner that was not in force when a run was made, and name the
    other files that changed since."""
    changed = set()
    for commit in commits:
        for name in study.own_files:
            if then(commit, name) != (study.root / name).read_bytes():
                if name in ("settings.json", "rule.py", "study.py"):
                    raise ValueError(f"MISMATCH {name} at {commit}")
                changed.add(name)
    return sorted(changed)


def whole(path, command, sha=None):
    record = fresh.load(path)
    if record is None or not fresh.matches(record, record["program"], command, sha or record["sha256"]):
        raise ValueError(f"MISMATCH record {path}")
    return record


def collect():
    """The result of every run by seed and source, after checking them all, and their commits."""
    seeds, out, records = study.seeds("series"), {}, []
    if {p.name for p in (study.root / "series").iterdir()} != set(map(str, seeds)):
        raise ValueError("MISMATCH streams")
    for seed in seeds:
        folder = study.path("series", n, seed, "stream").parent
        if {p.name for p in folder.iterdir()} != {f"{name}.json" for name in ("stream", *study.sources)}:
            raise ValueError(f"MISMATCH runs of {seed}")
        stream = whole(folder / "stream.json", study.generator(n, seed, study.pulls))
        records.append(stream)
        for source in study.sources:
            record = whole(folder / f"{source}.json", study.command(n, seed, source, study.pulls), stream["sha256"])
            study.acceptable(record["result"], stream["result"]["md5"], study.pulls)
            records.append(record)
            out[seed, source] = record["result"]
    if len({r["program"] for r in records}) != 1:
        raise ValueError("MISMATCH programs")
    return out, {r["commit"] for r in records}


def seed_row(seed, source, r):
    out = dict(seed=seed, source=source, failed_at=r["failed"], **{grid: r[grid] for grid in grids})
    if r["failed"] is not None:
        return out
    out.update(D=r["final"][1], second_half=r["selection"], **centre_tables.by_kind(n, r["final"]))
    if source != "oracle":
        out.update(grown(r, r["head_updates"]))
        owner, kind = fresh.found.owners(n), [k for k, _ in layout(n, 4)]
        errors = {(host, at): d for host, at, _, d in r["final"][7]}
        times, chosen = sorted({at for at, *_ in r["growth"]["events"]}), [v for v in r["items"] if v["looked"] is not None]
        hidden = [owner[v["host"]] for v in r["items"] if owner[v["host"]] < causes]
        out.update(items=len(r["items"]), copies=len(hidden) - len(set(hidden)),
                   gap=median(b - a for a, b in zip(times, times[1:])) if len(times) > 1 else None,
                   pulls_missed=sum(len(set(v["true"]) - set(v["selected"])) for v in chosen),
                   pulls_added=sum(len(set(v["selected"]) - set(v["true"])) for v in chosen),
                   refused=r["growth"]["refused"], silenced=sum(r.get("silenced_by_host", [])),
                   waited=None if None in (r["finest"], out["all_ready_at"]) else r["finest"] - out["all_ready_at"])
        for k in kinds[:2]:
            own = [errors[v["host"], v["born"]] for v in r["items"] if kind[owner[v["host"]]] == k]
            out[f"{k}_item"] = mean(own) if own else None
    out.update({k: r[k] for k in ("head_weights", "source_weights", "test_initial", *machine)})
    return out


def grown(r, end):
    """What was made and removed by a step. A coin's two handles share no hidden cause, so an item
    that went for one on the other was not a copy."""
    owner = fresh.found.owners(n)
    gone = [(owner[host], owner[by]) for at, host, _, by in r.get("removals", []) if at <= end]
    return centre_tables.grown(n, r, end) | dict(wrongly_removed=sum(a != b or a >= causes for a, b in gone))


def summed(rows):
    for source in study.sources:
        own = [row for row in rows if row["source"] == source]
        failed = any(row["failed_at"] is not None for row in own)
        for figure in dict.fromkeys(k for row in own for k in row if k not in ("seed", "source", "failed_at")):
            there = [row[figure] for row in own if row.get(figure) is not None]
            low, middle, high = fresh.found.layout["spread"](there)
            yield dict(source=source, figure=figure, streams=len(there), mean=mean(there) if there and not failed else None,
                       least=min(there, default=None), low=low, median=middle, high=high, most=max(there, default=None))


def times(runs, source, grid):
    return [runs[seed, source][grid] for seed in study.seeds("series")]


def ratios(runs):
    """Medians of each source's own arrivals, and the streams on which both arrive. `steps` is how
    far the ratio of medians is from the limit, in steps of the finest grid, late above zero."""
    for source in found:
        for grid in grids:
            a, b = times(runs, source, grid), times(runs, handed, grid)
            own = judge(rule, b, a)
            pairs = [x/y for x, y in zip(a, b) if None not in (x, y)]
            low, middle, high = fresh.found.layout["spread"](pairs)
            yield dict(source=source, grid=grid, arrivals=own["arrivals"], handed_arrivals=own["handed_arrivals"], median=own["median"],
                       handed_median=own["handed_median"], ratio_of_medians=own["ratio"],
                       steps=None if own["ratio"] is None else 16*log2(own["ratio"]/rule["factor"]), joint=len(pairs), low=low, paired=middle, high=high,
                       within_twice=sum(x <= rule["factor"]*y + rule["rounding"] for x, y in zip(a, b) if None not in (x, y)))


def deadline(runs):
    """Every found run at the last check up to the time that the rule allows for the median."""
    own = judge(rule, times(runs, handed, rule["decides"]), times(runs, found[0], rule["decides"]))["handed_median"]
    for source in found:
        for seed in study.seeds("series"):
            r = runs[seed, source]
            if own is None or r["failed"] is not None:
                continue
            allowed = rule["factor"]*own + rule["rounding"]
            at, d, *errors = max(row for row in r["checks"] if row[0] <= allowed)
            made = grown(r, at)
            yield dict(seed=seed, source=source, allowed=allowed, check=at, D=d, **dict(zip(kinds, errors, strict=True)),
                       below=int(d < study.centre.pin(n)), no_item=made["missed"], not_ready=made["not_ready"])


def verdicts(runs):
    out = {}
    for name in ("decides", "beside"):
        grid = rule[name]
        out[name] = dict(grid=grid, **{says: judge(rule, times(runs, handed, grid), times(runs, source, grid)) for source, says in rule["limits"].items()})
    out["grids_agree"] = {says: out["decides"][says]["verdict"] == out["beside"][says]["verdict"] for says in rule["limits"].values()}
    out["failed"] = [f"{source} on {seed}" for (seed, source), r in runs.items() if r["failed"] is not None]
    return out


def write(name, rows):
    rows = list(rows)
    with fresh.e2["output"](study.root / f"{name}.csv") as f:
        out = csv.DictWriter(f, list(dict.fromkeys(k for row in rows for k in row)), lineterminator="\n")
        out.writeheader()
        out.writerows(rows)
    print(name, len(rows), flush=True)


def build(runs):
    rows = [seed_row(seed, source, r) for (seed, source), r in runs.items()]
    return dict(seeds=rows, table=[*summed(rows)], ratios=[*ratios(runs)], deadline=[*deadline(runs)])


def main():
    study.check_commands()
    runs, commits = collect()
    changed = frozen(commits)
    tables, judged = build(runs), verdicts(runs)
    for name, rows in tables.items():
        write(name, rows)
    fresh.save(study.root / "verdict.json", dict(judged, changed_since=changed))
    print(judged, flush=True)


if __name__ == "__main__":
    main()
