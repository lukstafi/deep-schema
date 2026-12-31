"""Write the tables and the verdict of runs/e2-again from its records. No learner runs.

Read the fixed records that study.py names and write fixed paths in runs/e2-again only, under the
rules at the head of study.py. Nothing is written unless every run is there, on the one stream of
its seed and world and from one program, and settings.json was the same at every record's commit as
it is now.

seeds.csv has a row for each run and part. The part "after" is the time since the change and its
steps count from there. The part "before" is a run up to the change, and "whole" a run without one.
table.csv has a row for each arm. verdict.json applies the rule of settings.json. The recorded
learner of runs/e2-pair on the long stream has rows too. It has no `finest`, since it ran without
that grid.
"""
from collections import defaultdict
import csv
from statistics import mean
import subprocess
import sys

import rule
import study

# The tables of e2-change import the study beside them under the name that this folder's has here.
sys.modules["study"] = study.change
change_tables = study.module("change_tables", "runs/e2-change/tables.py")
sys.modules["study"] = study
classes, structure = change_tables.classes, change_tables.structure
keys = ("drawers", "seed", "world", "arm", "part")
times = ("finest", "fine", "T", "before_finest", "ready", "ready_convention", "ready_sticking", "last_stale", "first_made", "last_made")
errors = ("D", "second_half", *classes)


def whole(path, command, sha=None):
    record = study.fresh.load(path)
    if record is None or not study.fresh.matches(record, record["program"], command, sha or record["sha256"]):
        raise ValueError(f"MISMATCH record {path}")
    return record


def collect():
    """The result of every run, after checking them all."""
    out, records, streams = {}, [], {}
    for job in sorted(study.jobs()):
        n, seed, world, arm = job
        if job[:3] not in streams:
            made = whole(study.root / f"{n}-{seed}" / f"stream-{world}.json", study.generator(*job[:3]))
            records.append(made)
            streams[job[:3]] = made["sha256"]
        record = whole(study.path(*job), study.command(*job), streams[job[:3]])
        records.append(record)
        out[job] = record["result"]
        there, old = study.older(*job)
        if old is not None and study.moved(record["result"], old):
            raise ValueError(f"MISMATCH {job} against {there}")
    if len({r["program"] for r in records}) != 1:
        raise ValueError("MISMATCH programs")
    path = study.root / "settings.json"
    for commit in {r["commit"] for r in records}:
        if subprocess.run(["git", "show", f"{commit}:{path}"], capture_output=True).stdout != path.read_bytes():
            raise ValueError(f"MISMATCH settings at {commit}")
    for (n, seed, world, arm), r in out.items():
        # A smaller limit that is never reached leaves no trace but what is reserved for it.
        if (world, arm) == ("changed", "again"):
            alone, reserved = out[n, seed, "usual", "again"], ("head_reserved", "source_reserved")
            if alone["growth"]["first_full"] is None and alone["growth"]["refused"] == 0:
                a, b = ({k: v for k, v in x.items() if k not in reserved} for x in (r["before"], alone))
                if lines := study.moved(a, b):
                    raise ValueError(f"MISMATCH the part before the change of {n} {seed}: {lines[:5]}")
    return out


def lives(r):
    """Every item there was: handle, birth, first look, end and choice. A look or a choice is None if
    the record does not tell."""
    out = {(host, at): dict(host=host, born=at, looked=None, gone=None, by=None, chose=None) for at, host, *_ in r["growth"]["events"]}
    for at, host, pulls in r.get("choices", []):
        out[host, at].update(looked=at, chose=set(pulls))
    for v in (*((r.get("before") or {}).get("items", [])), *r["items"]):
        if v["looked"] is not None:
            out[v["host"], v["born"]].update(looked=v["looked"], chose=set(v["selected"]))
    for at, host, born, by in r.get("removals", []):
        out[host, born].update(gone=at, by=by)
    return list(out.values())


def ready(own):
    """From when a cause has had a looked item without a gap, by its items."""
    there = [v["looked"] for v in own if v["gone"] is None and v["looked"] is not None]
    if not there:
        return None
    since = min(there)
    for v in sorted((v for v in own if v["gone"] is not None and v["looked"] is not None), key=lambda v: -v["gone"]):
        if v["looked"] < since <= v["gone"]:
            since = v["looked"]
    return since


def items(n, r, places, since, held):
    """What the items did after the step `since`, held against the layout that is true then. held has the items
    there at that step. One of them stands for a cause only if the change left the cause alone."""
    names, old, new = structure(n, places)
    truth = defaultdict(set)
    for a, part in new.items():
        if not names[part].startswith("coin"):
            truth[part].add(a)
    part = lambda a: new[a] if new[a] in truth else None
    every = lives(r)
    mine = [v for v in every if v["born"] > since]
    stands = lambda v: v["born"] > since or old[v["host"]] == new[v["host"]] and names[new[v["host"]]].endswith("stayed")
    of = {c: [v for v in every if part(v["host"]) == c and (v["born"] > since or (v["host"], v["born"]) in held and stands(v))] for c in truth}
    copies = sum(any(w is not v and (w["born"] < v["born"] or w["born"] == v["born"] and every.index(w) < every.index(v))
                     and (w["gone"] is None or w["gone"] > v["born"]) for w in of[part(v["host"])]) for v in mine if part(v["host"]) is not None)
    out = dict(made=len(mine), copies_made=copies, coin_items=sum(part(v["host"]) is None for v in mine),
               missed=sum(not own for own in of.values()))
    times = {c: ready(own) for c, own in of.items()}
    out["not_ready"] = sum(t is None for t in times.values())

    def last(which):
        own = [t for c, t in times.items() if which(names[c])]
        return None if None in own or not own else max(max(own) - since, 0)
    out.update(ready=last(lambda k: True), ready_convention=last(lambda k: k == "convention"),
               ready_sticking=last(lambda k: k in ("sticking", "sticking_new", "sticking_stayed")))
    gone = [v for v in every if v["gone"] is not None and v["gone"] > since]
    truly = lambda v: truth.get(new[v["host"]], set())
    own_look = [v for v in gone if v["by"] is None]
    right = [v for v in own_look if v["chose"] is not None and v["chose"] <= truly(v)]
    wrong = [v for v in own_look if v["chose"] is not None and not v["chose"] <= truly(v)]
    stale = [v for v in wrong if v["born"] <= since]
    out.update(wrongly_removed=len(right) + sum(v["by"] is not None and (part(v["host"]) is None or part(v["host"]) != part(v["by"])) for v in gone),
               stale_removed=len(stale), corrected=len(wrong) - len(stale), removed_unread=len(own_look) - len(right) - len(wrong),
               copies_removed=sum(v["by"] is not None for v in gone), last_stale=max((v["gone"] - since for v in stale), default=None),
               first_made=min((v["born"] - since for v in mine), default=None), last_made=max((v["born"] - since for v in mine), default=None))
    if "choices" in r:
        out.update(wrong_choices=sum(not v["chose"] <= truly(v) for v in mine), short_choices=sum(not truly(v) <= v["chose"] for v in mine))
    left = [v for v in every if v["gone"] is None and v["chose"] is not None]
    out.update(items=len(r["items"]), wrong_left=sum(not v["chose"] <= truly(v) for v in left), short_left=sum(not truly(v) <= v["chose"] for v in left))
    moves = sorted([(v["born"], 1) for v in every] + [(v["gone"], -1) for v in gone] + [(v["gone"], -1) for v in every if v["gone"] is not None and v["gone"] <= since])
    there, most = 0, len(held)
    for at, move in moves:
        there += move
        most = max(most, there if at > since else 0)
    return dict(out, most_items=most, refused=r["growth"]["refused"])


def figures(n, r, places, since, held, before):
    names = structure(n, places)[0]
    kinds = {k: mean(d for d, name in zip(r["final"][6], names, strict=True) if name == k) for k in classes if k in names}
    # A run without the finer grid, or without a time before the change, has no such figure. That is no miss.
    finely = {k: x["finest"] for k, x in (("finest", r), ("before_finest", before)) if x and "finest" in x}
    return dict(finely, fine=r["fine"], T=r["T"], D=r["final"][1], second_half=r["selection"],
                **kinds, **items(n, r, places, since, held), waiting_counters=r.get("waiting_counters"))


def seed_rows(job, r):
    n, seed, world, arm = job
    own, same = dict(zip(keys, job)), list(range(n))
    if study.split(n, world) is None:
        return [dict(own, part="whole", **figures(n, r, same, 0, set(), None), processor_seconds=r["processor_seconds"])]
    before, out, since, held = r["before"], [], 0, set()
    if before is not None:
        out.append(dict(own, part="before", **figures(n, before, same, 0, set(), None), processor_seconds=None))
        since, held = study.split(n, world), {(v["host"], v["born"]) for v in before["items"]}
    last = figures(n, r, r["places"], since, held, before)
    if before is not None:
        last["refused"] -= before["growth"]["refused"]
    return [*out, dict(own, part="after", **last, processor_seconds=r["processor_seconds"])]


def summarise(own):
    out = {k: own[0][k] for k in keys if k != "seed"}
    for k in dict.fromkeys(k for r in own for k in r):
        there = [r[k] for r in own if r.get(k) is not None]
        if k in keys:
            continue
        if k in times:
            out.update({f"{k}_streams": len(there), k: rule.middle(r[k] for r in own)})
        elif there:
            out[k] = mean(there) if k in (*errors, "waiting_counters", "processor_seconds") else max(there) if k == "most_items" else sum(there)
    return out


def write(name, rows):
    fields = dict.fromkeys(k for r in rows for k in r)
    with study.fresh.e2["output"](study.root / name) as f:
        writer = csv.DictWriter(f, fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def verdict(rows):
    by, own = defaultdict(list), study.settings["rule"]
    for r in rows:
        by[r["drawers"], r["world"], r["arm"], r["part"]].append(r)
    out = {}
    for n in study.sizes:
        def of(world, arm, part="after"):
            return by[n, world, arm, part]
        one = out[str(n)] = dict(
            early={world: rule.early(of(world, "again"), of(world, "slower")) for world in ("changed", "shifted")},
            keeps=rule.keeps(of("usual", "again", "whole"), of("usual", "waiting", "whole"), own["ratio"]),
            fresh=rule.fresh(of("changed", "again"), of("changed", "again-fresh"), own["fresh_ratio"]),
            narrow=rule.early(of("changed", "narrow"), of("changed", "slower")))
        one["works"] = one["early"]["changed"]["says"] == "yes" and one["keeps"]["yes"]
    return dict(works=all(v["works"] for v in out.values()), **out)


def main():
    results = collect()
    rows = [row for job, r in results.items() for row in seed_rows(job, r)]
    for n in study.sizes:
        for seed in study.seeds:
            path = study.pair.path(n, seed, "lean", "weeded-centred", "steady")
            r = whole(path, study.pair.command(n, seed, "lean", "weeded-centred", "steady"))["result"]
            rows += seed_rows((n, seed, "long", "slower"), r)
    rows.sort(key=lambda r: [r[k] for k in ("drawers", "world", "arm", "part", "seed")])
    groups = defaultdict(list)
    for r in rows:
        groups[r["drawers"], r["world"], r["arm"], r["part"]].append(r)
    judged = verdict(rows)
    write("seeds.csv", rows)
    write("table.csv", [summarise(own) for own in groups.values()])
    study.fresh.save(study.root / "verdict.json", judged)
    for n in map(str, study.sizes):
        v = judged[n]
        print(n, "early", {w: e["says"] for w, e in v["early"].items()}, "keeps", v["keeps"]["yes"], v["keeps"]["fails"],
              "not late", v["fresh"]["not_late"], "narrow", v["narrow"]["says"], "works", v["works"])


if __name__ == "__main__":
    main()
