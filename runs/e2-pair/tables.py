"""Write the tables and the verdict of runs/e2-pair from its records and from those with today's
step in runs/e2-change/trial. No learner runs.

Read the fixed records that study.py names and write fixed paths in runs/e2-pair only, under the
rules at the head of study.py. Nothing is written unless every run is there, receipts included, on
the one stream of its seed and from one program, and settings.json was the same at every record's
commit as it is now.

seeds.csv has a row for each run and world. The world "ordinary" is the part of a run before the
change, which is the usual stream. table.csv has one for each arm. verdict.json applies the rule of
settings.json.
"""
from collections import defaultdict
import csv
import importlib.util
from math import inf, prod, sqrt
from statistics import mean, median
import subprocess
import sys

import study

# The tables of e2-change import the study beside them under the name that this folder's has here.
sys.modules["study"] = study.change
spec = importlib.util.spec_from_file_location("change_tables", "runs/e2-change/tables.py")
change_tables = importlib.util.module_from_spec(spec)
spec.loader.exec_module(change_tables)
sys.modules["study"] = study
rule, seeds = study.settings["rule"], study.seeds
classes, structure = change_tables.classes, change_tables.structure


def whole(path, command, sha=None):
    record = study.fresh.load(path)
    if record is None or not study.fresh.matches(record, record["program"], command, sha or record["sha256"]):
        raise ValueError(f"MISMATCH record {path}")
    return record


def collect():
    """The result of every run, after checking them all. An arm with today's step has a receipt
    here and its result in runs/e2-change/trial."""
    out, records, streams = {}, [], {}
    for job in sorted(study.jobs()):
        n, seed, source, arm, world = job
        key = (n, seed, world)
        if key not in streams:
            made = whole(study.root / f"{n}-{seed}" / f"stream-{world}.json", study.generator(*key))
            records.append(made)
            streams[key] = made["sha256"]
        record = whole(study.path(*job), study.command(*job), streams[key])
        records.append(record)
        out[job] = record["result"]
        if not study.centred(arm):
            old = study.older(n, seed, source, arm)
            if record["result"]["plain"] != study.plain(old):
                raise ValueError(f"MISMATCH receipt of {job}")
            out[job] = dict(old, processor_seconds=record["result"]["processor_seconds"])
    if len({r["program"] for r in records}) != 1:
        raise ValueError("MISMATCH programs")
    path = study.root / "settings.json"
    for commit in {r["commit"] for r in records}:
        if subprocess.run(["git", "show", f"{commit}:{path}"], capture_output=True).stdout != path.read_bytes():
            raise ValueError(f"MISMATCH settings at {commit}")
    return out


def by_class(names, r):
    return {name: mean(d for d, k in zip(r["final"][6], names, strict=True) if k == name) for name in classes if name in names}


def mean_columns(n, r):
    """How far the running means of the inputs are from one half: of the items alive at the end, and
    of those that went by their own look. moved is the furthest that the mean of an input after the
    change is from its mean before it, over the inputs alive at both ends. moved_gone is the same
    for items that were there at the change and went later, up to their going. fold_apart is a root
    mean square over the 2N heads, so no answer moved by more than fold_bound."""
    if "means" not in r:
        return {}
    out = {}
    if r["means"]:
        out["mean_off"] = max(abs(m - 0.5) for m in r["means"])
    if r.get("folds"):
        out.update(folds=len(r["folds"]), fold_off=max(abs(m - 0.5) for _, _, m, _ in r["folds"]),
                   fold_apart=max(apart for *_, apart in r["folds"]), fold_bound=max(apart for *_, apart in r["folds"])*sqrt(2*n))
    before = r.get("before")
    if before:
        def seen(x):
            items = x.get("items")
            born = [(v["host"], v["born"]) for v in items] if items is not None else [(i, 0) for i in range(len(x["means"]))]
            return {key: (m, x["head_updates"] - key[1]) for key, m in zip(born, x["means"], strict=True)}
        old, new = seen(before), seen(r)
        born = {(at, host): made for at, host, made, by in r.get("removals", []) if by is None}
        gone = {(host, born[at, host]): (m, at - born[at, host]) for at, host, m, _ in r.get("folds", [])}
        for name, later in (("moved", new), ("moved_gone", gone)):
            both = [(old[k], later[k]) for k in old.keys() & later.keys()]
            if both:
                out[name] = max(abs((m2*n2 - m1*n1)/(n2 - n1) - m1) for (m1, n1), (m2, n2) in both)
    return out


def seed_rows(n, seed, source, arm, world, r):
    restarted = study.arms[arm]["start"] == "means"

    def row(world, r, places):
        names, _, new = structure(n, places)
        r = dict(r, before=r.get("before"))
        held = {(v["host"], v["born"]) for v in r["before"]["items"]} if r["before"] and "items" in r["before"] else set()
        gone = change_tables.removal_columns(r, names, new, held, False) if "removals" in r else {}
        return dict(drawers=n, seed=seed, source=source, arm=arm, world=world, T=r["T"], fine=r["fine"], D=r["final"][1],
                    second_half=r["selection"], **by_class(names, r), items=len(r["items"]) if "items" in r else None,
                    made=len(r["growth"]["events"]) if r["growth"] else None, stale_removed=gone.get("stale_removed"),
                    unchanged_removed=gone.get("unchanged_removed"), **({} if restarted else mean_columns(n, r)), processor_seconds=r["processor_seconds"])

    if world == "steady":
        return [row(world, r, range(n))]
    before, out = r["before"], []
    if before and not restarted:
        out.append(row("ordinary", before, range(n)))
        del out[-1]["processor_seconds"]
    return [*out, row("changed", r, r["places"])]


def middle(times):
    """The median, with a miss as later than any time."""
    out = median(inf if t is None else t for t in times)
    return None if out == inf else out


def later(a, b):
    return (inf if a is None else a) > (inf if b is None else b)


def ratios(a, b):
    return {k: prod(x[k]/y[k] for x, y in zip(a, b, strict=True))**(1/len(a)) for k in ("D", "second_half")}


def no_worse(a, b):
    out = dict(ratios(a, b), **{g: [middle(r[g] for r in own) for own in (a, b)] for g in ("T", "fine")})
    out["yes"] = all(out[k] <= rule["ratio"] for k in ("D", "second_half")) and not any(later(*out[g]) for g in ("T", "fine"))
    return out


def verdict(rows):
    runs = defaultdict(list)
    for r in rows:
        runs[r["drawers"], r["source"], r["arm"], r["world"]].append(r)
    out = {}
    for n in study.sizes:
        for source in ("found", "lean"):
            def of(arm, world="changed"):
                return runs[n, source, arm, world]
            pair, own = "weeded-centred", {}
            own["recovers"] = sum(r["fine"] is not None for r in of(pair))
            own["changed"] = {arm: no_worse(of(pair), of(arm)) for arm in ("weeded", "kept-centred")}
            own["ordinary"] = {arm: no_worse(of(pair, "ordinary"), of(arm, "ordinary")) for arm in ("weeded", "kept-centred")}
            own["steady"] = {"kept-centred": no_worse(of(pair, "steady"), of("kept-centred", "steady"))}
            one, start = (middle(r["fine"] for r in of(arm)) for arm in (pair, "fresh-centred"))
            own["fresh"] = dict(ratios(of(pair), of("fresh-centred")), fine=[one, start], yes=not later(one, start and start*2**0.25 + 1))
            own["together"] = own["recovers"] == len(seeds) and own["fresh"]["yes"] and all(
                v["yes"] for world in ("changed", "ordinary", "steady") for v in own[world].values())
            out[f"{n} {source}"] = own
        for source in study.sources:
            pair = "kept-centred" if source == "oracle" else "weeded-centred"
            old, new = (runs[n, source, arm, "changed"] for arm in (pair, f"{pair}-means"))
            share = ratios(new, old)
            earlier = sum(later(a["fine"], b["fine"]) for a, b in zip(old, new, strict=True))
            out.setdefault(f"{n} {source}", {})["old_means"] = dict(share, earlier=earlier, hold_back=earlier >= 2 or min(share.values()) < 0.9)
    return out


def summarise(own):
    first = own[0]
    out = {k: first[k] for k in ("drawers", "source", "arm", "world")}
    for g in ("T", "fine"):
        out.update({f"{g}_arrivals": sum(r[g] is not None for r in own), f"{g}_median": middle(r[g] for r in own)})
    for k in ("D", "second_half", *classes, "items", "made", "stale_removed", "unchanged_removed", "processor_seconds"):
        if first.get(k) is not None:
            out[k] = mean(r[k] for r in own)
    for k in ("mean_off", "folds", "fold_off", "fold_apart", "fold_bound", "moved", "moved_gone"):
        if any(k in r for r in own):
            out[k] = (sum if k == "folds" else max)(r[k] for r in own if k in r)
    return out


def write(name, rows):
    fields = dict.fromkeys(k for r in rows for k in r)
    with study.fresh.e2["output"](study.root / name) as f:
        writer = csv.DictWriter(f, fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main():
    rows = [row for job, r in collect().items() for row in seed_rows(*job, r)]
    groups = defaultdict(list)
    for r in rows:
        groups[r["drawers"], r["source"], r["arm"], r["world"]].append(r)
    judged = verdict(rows)
    write("seeds.csv", rows)
    write("table.csv", [summarise(own) for own in groups.values()])
    study.fresh.save(study.root / "verdict.json", judged)
    for key, own in judged.items():
        print(key, "together" if own.get("together") else own.get("together"), "old means hold it back:", own["old_means"]["hold_back"])


if __name__ == "__main__":
    main()
