"""Write the tables of runs/e2-copies from its records, choose the rule on the trial seeds and
put the series to the test. No learner runs.

Rows, means and ratios are those of runs/e2-fresh/tables.py, with columns for what was made and
removed. Nothing is written unless every run of the phase is there, whole, with its command, on
one stream a seed and from one program. For the series, settings.json and selection.json must
also have been the same at every record's commit as they are now. Writes fixed paths in
runs/e2-copies only, under the rules of runs/e2-fresh/study.py. The only argument is the phase.
"""
import argparse
import importlib.util
from math import sqrt
from statistics import median
import subprocess
import sys

import study

# The tables of the fresh series ask the module "study" for their folder and their runs.
sys.modules["study"] = study.fresh
spec = importlib.util.spec_from_file_location("fresh_tables", "runs/e2-fresh/tables.py")
fresh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fresh)
sys.modules["study"] = study
owners = study.fresh.found.owners
fresh.item_arms = study.arms
fresh.comparisons = [(arm, "supplied") for arm in study.arms if arm != "supplied"]
row_of, mean_of = fresh.seed_row, fresh.summarise


def lives(r):
    """Every item there was as host, admission, removal and speaker, in the order of admission."""
    gone = {(host, born): (at, by) for at, host, born, by in r.get("removals", [])}
    if not r["growth"]["events"]:
        return [(v["host"], v["born"], None, None) for v in r["items"]]
    return [(host, at, *gone.get((host, at), (None, None))) for at, host, *_ in r["growth"]["events"]]


def removal_rows(n, seed, arm, r):
    """Each removed item. It was a copy if the item that spoke for it has the same cause. A coin
    has none."""
    owner, parts, seen, out = owners(n), list(study.fresh.found.layout["layout"](n, 4)), set(), []
    for host, born, at, by in lives(r):
        part = owner[host]
        if at is not None:
            out.append(dict(drawers=n, seed=seed, arm=arm, host=host, part=part, kind=parts[part][0], admitted=born, removed=at,
                            speaker=by, copy=int(owner[by] == part and parts[part][0] != "coin"), first=int(part not in seen)))
        seen.add(part)
    return out


def seed_row(n, seed, arm, r, items, causes):
    """The causes come first among the parts, then the coins, whose items are no copies."""
    out = row_of(n, seed, arm, r, items, causes)
    every, removed, owner = lives(r), removal_rows(n, seed, arm, r), owners(n)
    wrong = sum(not v["copy"] for v in removed)
    if r["failed"] is not None:
        return dict(out, wrongly_removed=wrong)
    looks = [min((v["looked"] for v in items if v["part"] == c["part"] and v["looked"] is not None), default=None) for c in causes]
    caused = [owner[host] for host, *_ in every if owner[host] < len(causes)]
    out.update(made=len(every), copies_made=len(caused) - len(set(caused)), removed=len(removed),
               wrongly_removed=wrong, firsts_removed=sum(v["first"] for v in removed),
               most_alive=max(sum(born <= t and (at is None or at > t) for _, born, at, _ in every) for _, t, *_ in every) if every else 0,
               silenced=sum(r.get("silenced_by_host", [])), silenced_hosts=sum(map(bool, r.get("silenced_by_host", []))),
               looked_covered=sum(t is not None for t in looks), all_looked_at=None if None in looks else max(looks))
    return out


def summarise(rows):
    """all_looked_at has no mean if a stream lacks it, so the table leaves it out. A failed run
    is one stream that is not covered."""
    out = mean_of([{k: v for k, v in r.items() if k != "all_looked_at"} for r in rows])
    out.update(seeds_all_looked=sum(r.get("all_looked_at") is not None for r in rows))
    return out


fresh.seed_row, fresh.summarise = seed_row, summarise


def time_row(n, seed, arm, r, handed):
    """Where the time of one stream goes. The last cause is the one whose item looks last, or
    one without such an item if there is any. Its first item may have gone again, so its
    admission stands beside that of the item which looked first. limit is twice the time of the
    handed items on this stream, and error_at_limit the error at that check."""
    out = dict(drawers=n, seed=seed, arm=arm)
    if r["failed"] is not None:
        return out
    owner, made, looks = owners(n), {}, {}
    for host, born, *_ in lives(r):
        made.setdefault(owner[host], born)
    for v in r["items"]:
        if v["looked"] is not None:
            looks[owner[v["host"]]] = min(looks.get(owner[v["host"]], (v["looked"], v["born"])), (v["looked"], v["born"]))
    causes = [part for part, (kind, _) in enumerate(study.fresh.found.layout["layout"](n, 4)) if kind != "coin"]
    # Among causes nobody looked at, one that never had an item comes before one that had.
    never = 65536*n + 1
    last = max(causes, key=lambda part: (looks.get(part, (never,))[0], made.get(part, never), -part))
    looked, admitted = looks.get(last, (None, None))
    limit = 2*handed["T"] if handed["T"] is not None else None
    out.update(first_look=min((at for at, _ in looks.values()), default=None), last_cause=last, first_item=made.get(last),
               item=admitted, looked=looked, fine=r["fine"], T=r["T"],
               look_to_fine=None if None in (looked, r["fine"]) else r["fine"] - looked, limit=limit,
               error_at_limit=next((b[1] for b in r["blocks"] if b[0] == limit), None))
    return out


def choose(rows, faster):
    """The rule for the series by the lines of settings.json, from rows of seeds.csv."""
    figures = {}
    for rule in study.settings["added"]:
        own = [r for r in rows if r["arm"] == f"{rule}-half"]
        done = [r for r in own if r["failed_at"] is None]
        times = [[r["fine"] for r in own if r["drawers"] == n and r["fine"] is not None] for n in study.sizes]
        figures[rule] = dict(
            streams=len(own), whole=sum(r["T"] is not None and r["all_looked_at"] is not None for r in done),
            wrong=sum(r["wrongly_removed"] for r in own), time=sqrt(median(times[0])*median(times[1])) if all(times) else None)
    first, both = figures["first"], figures["both"]
    if first["whole"] != both["whole"]:
        winner, line = max(figures, key=lambda k: figures[k]["whole"]), "whole"
    elif first["wrong"] != both["wrong"]:
        winner, line = min(figures, key=lambda k: figures[k]["wrong"]), "wrong"
    else:
        quick = None not in (first["time"], both["time"]) and first["time"] <= faster*both["time"]
        winner, line = "first" if quick else "both", "time"
    return dict(winner=winner, line=line, figures=figures)


def judge(table):
    """The test of settings.json for every arm that finds its items, from rows of table.csv."""
    test, out = study.settings["test"], {}
    for n in study.sizes:
        own = {r["arm"]: r for r in table if r["drawers"] == n}
        if any(r["seeds"] != test["seeds"] for r in own.values()):
            raise ValueError("MISMATCH number of seeds")
        handed = own.pop("supplied")["T_median"]
        out[str(n)] = dict(handed=handed, arms={})
        for arm, r in own.items():
            looked, middle = r["seeds_all_looked"], r["T_median"]
            covered = 2*looked > test["seeds"]
            arrived = 2*r["T_arrivals"] > test["seeds"] and handed is not None and middle <= test["factor"]*handed
            out[str(n)]["arms"][arm] = dict(covered=covered, arrived=arrived, met=covered and arrived, streams_covered=looked,
                                            arrivals=r["T_arrivals"], median=middle)
    return out


def frozen(commits):
    """Refuse a test, an arm, a seed or a choice that was not in force when a run was made."""
    for path in (study.root / "settings.json", study.root / "selection.json"):
        for commit in commits:
            if subprocess.run(["git", "show", f"{commit}:{path}"], capture_output=True).stdout != path.read_bytes():
                raise ValueError(f"MISMATCH {path.name} at {commit}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=["trial", "series"], default="series")
    phase = parser.parse_args().phase
    runs, commits = fresh.collect(phase)
    if phase == "series":
        frozen(commits)
    out = fresh.build(runs)
    out["ratios"] = [r for r in out["ratios"] if r["arm"] in study.ran(phase)]
    out["removals"] = [row for (n, seed, arm), r in sorted(runs.items()) for row in removal_rows(n, seed, arm, r)]
    out["times"] = [time_row(n, seed, arm, r, runs[n, seed, "supplied"]) for (n, seed, arm), r in sorted(runs.items())]
    for name, rows in out.items():
        fresh.write(f"{'trial-' if phase == 'trial' else ''}{name}.csv", rows)
    name, made = (("selection", choose(out["seeds"], study.settings["choice"]["faster"])) if phase == "trial"
                  else ("verdict", judge(out["table"])))
    study.fresh.save(study.root / f"{name}.json", made)
    print(made, flush=True)


if __name__ == "__main__":
    main()
