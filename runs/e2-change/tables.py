"""Write the tables and the verdicts of the changed workshop from its records. No learner runs.

Read the fixed records of one phase, the settings and the E2 pins. Write fixed paths in
runs/e2-change only, under the rules at the head of study.py. The only argument is the phase.
Nothing is written unless every run of the phase is there, whole, with the command that
settings.json gives it, on one stream a seed and from one program. For the series settings.json
must also have been the same at every record's commit as it is now, so that no rule is written
after its runs. The trial seeds get tables and no verdict.
"""
import argparse
from collections import defaultdict
import csv
from statistics import mean
import subprocess

import study

e2, layout = study.e2, study.fresh.found.layout
arms, rule = study.arms, study.settings["rule"]
pins = study.fresh.found.climb.pins
grids = dict(T="T", fine="fine")
classes = ("convention", "sticking_stayed", "sticking_new", "coin_stayed", "coin_new")
costs = ("head_weights", "source_weights", "source_auxiliary", "test_weights", "head_updates", "source_updates", "test_fits",
         "processor_seconds", "steps_per_second", "peak_heap_bytes")


def frozen(commits):
    """Refuse a rule, arm or seed that was not in force when a run was made."""
    path = study.root / "settings.json"
    for commit in commits:
        if subprocess.run(["git", "show", f"{commit}:{path}"], capture_output=True).stdout != path.read_bytes():
            raise ValueError(f"MISMATCH settings at {commit}")


def collect(phase):
    """Every result by size, seed and arm after checking them all, and the commits they ran at."""
    expected, programs, commits, out = study.jobs(phase), set(), set(), {}
    names = defaultdict(lambda: {"stream.json"})
    for n, seed, arm in expected:
        names[n, seed].add(f"{arm}.json")
    if {p.name for p in (study.root / phase).iterdir()} != {f"{n}-{seed}" for n, seed in names}:
        raise ValueError("MISMATCH streams")
    for key, own in names.items():
        folder = study.folder(phase, *key)
        if {p.name for p in folder.iterdir()} != own:
            raise ValueError(f"MISMATCH runs of {folder.name}")
        made = study.fresh.load(folder / "stream.json")
        if made is None or not study.fresh.matches(made, made["program"], study.generator(*key), made["sha256"]):
            raise ValueError(f"MISMATCH stream {folder.name}")
        for name in own:
            record = study.fresh.load(folder / name)
            arm = name.removesuffix(".json")
            if arm != "stream":
                if record is None or not study.fresh.matches(record, record["program"], study.command(*key, arm), made["sha256"]) or (
                        record["result"]["places"] != made["result"]["places"]):
                    raise ValueError(f"MISMATCH record {folder.name} {arm}")
                out[(*key, arm)] = record["result"]
            programs.add(record["program"])
            commits.add(record["commit"])
    if len(programs) != 1:
        raise ValueError("MISMATCH programs")
    return out, commits


def structure(n, places):
    """The kind of each part, the class of each part after the change, and the part of each
    handle before and after it. A part keeps its number and its kind."""
    parts = list(layout["layout"](n, 4))
    old = {a: i for i, (_, handles) in enumerate(parts) for a in handles}
    new = {a: old[2*places[a//2] + a % 2] for a in old}
    kinds = [kind for kind, _ in parts]
    stayed = {old[2*d] for d, place in enumerate(places) if d == place}
    names = [kind if kind == "convention" else f"{kind}_{'stayed' if i in stayed else 'new'}" for i, kind in enumerate(kinds)]
    return names, old, new


def mates(n, places):
    """How many of its three mates a convention drawer keeps, on average."""
    return mean(sum(d != e and d//4 == e//4 and places[d]//4 == places[e]//4 for e in range(n//2)) for d in range(n//2))


def item_columns(n, r, own):
    """What the items at the end and at the change have to do with the changed causes. An
    item is older than the change if the record at the change has it. Its step alone would
    not tell, since items handed over at the change have the change's own step. In the source
    lean an item keeps the handles it chose from getting another."""
    names, _, new = structure(n, r["places"])
    before = r["before"]
    held = {(v["host"], v["born"]) for v in before["items"]} if before else set()
    earlier = before["growth"]["events"] if before else []
    since = [(v["host"], v["born"]) not in held for v in r["items"]]
    causes = [i for i, name in enumerate(names) if not name.startswith("coin")]
    made = [i for i in causes if name_is_new(names[i])]
    late = {new[v["host"]] for v, new_one in zip(r["items"], since) if new_one}
    every = {new[v["host"]] for v in r["items"]}
    out = dict(items=len(r["items"]), items_since=sum(since),
               stale=sum(not new_one and name_is_new(names[new[v["host"]]]) for v, new_one in zip(r["items"], since)),
               coin_items=sum(names[new[v["host"]]].startswith("coin") for v in r["items"]),
               new_causes=len(made), new_covered=len(late & set(made)), covered=len(late & set(made)) + len(every & (set(causes) - set(made))),
               admissions=len({e[0] for e in r["growth"]["events"] if e not in earlier}))
    if before:
        taken = {host for host, _ in held}
        free = [sum(new[a] == i and a not in taken for a in new) for i, name in enumerate(names) if name == "convention"]
        out.update(before_items=len(held), fewest_free=min(free))
        if own["source"] == "lean":
            taken |= {a for v in before["items"] for a in v.get("selected", ())}
            out.update(fewest_open=min(sum(new[a] == i and a not in taken for a in new) for i, name in enumerate(names) if name == "convention"))
    if "removals" in r:
        out.update(removal_columns(r, names, new, held, own["start"] == "deleted"))
    return out


def removal_columns(r, names, new, held, deleted):
    """What went. A copy names the item that spoke for its handle. Where the change deletes
    every item nothing else goes. Else an item without a speaker went by its own look, and it
    was stale if it was there at the change, which then moved its drawer or its group. The
    others are on a cause that had not changed. Most often such an item chose a pull too many."""
    before = r["before"]
    earlier = before["removals"] if before else []
    since = r["removals"][len(earlier):]
    out = dict(removed_before=len(earlier), removed=len(since), copies_removed=sum(by is not None for *_, by in since))
    if deleted:
        return out
    stale = [at for at, host, born, by in since if by is None and (host, born) in held and name_is_new(names[new[host]])]
    return dict(out, stale_removed=len(stale), unchanged_removed=sum(v[3] is None for v in r["removals"]) - len(stale),
                last_stale_gone=max(stale) - before["head_updates"] if stale else 0)


def name_is_new(name):
    return name == "convention" or name.endswith("_new")


def seed_row(n, seed, arm, r):
    own, before = arms[arm], r["before"]
    out = dict(drawers=n, seed=seed, arm=arm, mates=mates(n, r["places"]), failed_at=r["failed"],
               before_T=before and before["T"], before_fine=before and before["fine"], T=r["T"], fine=r["fine"])
    if before and before["final"]:
        out.update(before_D=before["final"][1])
    if r["failed"] is not None:
        return out
    names, _, _ = structure(n, r["places"])
    out.update(D=r["final"][1], below=int(r["final"][1] < pins[n]), first_D=r["blocks"][0][1],
               second_half=r["selection"])
    out.update((name, mean(d for d, k in zip(r["final"][6], names, strict=True) if k == name)) for name in classes)
    out.update((k, r[k]) for k in costs)
    if r["growth"] is not None:
        out.update(item_columns(n, r, own))
    return out


def summarise(rows):
    """One arm at one size. Failed runs count in the arrivals and leave every mean blank but
    the errors of the other streams that miss."""
    first = rows[0]
    out = dict(drawers=first["drawers"], arm=first["arm"], seeds=len(rows), failed=sum(r["failed_at"] is not None for r in rows))
    kept = arms[first["arm"]]["start"] != "fresh"
    for grid in grids:
        if kept:
            out[f"before_{grid}_arrivals"] = sum(r[f"before_{grid}"] is not None for r in rows)
        times = [r[grid] for r in rows if r[grid] is not None]
        out.update(zip((f"{grid}_arrivals", f"{grid}_low", f"{grid}_median", f"{grid}_high"), (len(times), *layout["spread"](times)),
                       strict=True))
    if kept:
        out["before_and_after"] = sum(r["before_fine"] is not None and r["fine"] is not None for r in rows)
    missed = [r for r in rows if r["fine"] is None and r["failed_at"] is None]
    errors = {f"missed_{name}": mean(r[name] for r in missed) for name in ("D", *classes)} if missed else {}
    if out["failed"]:
        return dict(out, **errors)
    skip = ("drawers", "seed", "arm", "failed_at", *grids, *(f"before_{g}" for g in grids))
    out.update((k, sum(r[k] for r in rows) if k == "below" else mean(r[k] for r in rows)) for k in first if k not in skip)
    return dict(out, **errors)


def beside(a, b):
    """How many streams are later, tied and earlier in a than in b. None is a miss, later than
    any arrival."""
    if a.keys() != b.keys():
        raise ValueError("MISMATCH streams of two arms")
    late = [[float("inf") if own[s] is None else own[s] for s in sorted(a)] for own in (a, b)]
    pairs = list(zip(*late))
    return dict(later=sum(x > y for x, y in pairs), tied=sum(x == y for x, y in pairs), earlier=sum(x < y for x, y in pairs))


def others(arm):
    """The arms one is set beside: its fresh start, and for found items the deletion."""
    source = arms[arm]["source"]
    out = [name for name, own in arms.items() if own["source"] == source and own["start"] == "fresh"]
    if source == "found" and rule["deleted"] in arms:
        out.append(rule["deleted"])
    return [name for name in out if name != arm and arms[arm]["start"] != "fresh"]


def pair_rows(n, rows):
    ran = {r["arm"] for r in rows}
    for arm in arms:
        for other in others(arm) if arm in ran else ():
            for grid in grids:
                a, b = ({r["seed"]: r[grid] for r in rows if r["arm"] == name} for name in (arm, other))
                medians, joint, low, middle, high = layout["ratio"](*({s: v for s, v in x.items() if v is not None} for x in (a, b)))
                yield dict(drawers=n, grid=grid, arm=arm, against=other, **beside(a, b), ratio_of_medians=medians, joint=joint,
                           low=low, median=middle, high=high)


def recovers(times):
    count = sum(v is not None for v in times.values())
    return "yes" if count > rule["most"] else "no" if rule["seeds"] - count > rule["most"] else "no verdict"


def against(a, b):
    p = beside(a, b)
    if abs(p["later"] - p["earlier"]) >= rule["lead"]:
        return "slower" if p["later"] > p["earlier"] else "faster"
    return "no clear difference" if recovers(a) == recovers(b) == "yes" else "no verdict"


def collection(fresh, deleted):
    if fresh == "slower":
        return "first" if deleted == "slower" else "not shown to be the items"
    return {"faster": "what was built helps", "no clear difference": "need not come first"}.get(fresh, "undecided")


def enough(recovers, fresh):
    if recovers == "no" or fresh == "slower":
        return "no"
    return "yes" if recovers == "yes" and fresh in ("faster", "no clear difference") else "undecided"


def decide(before, after):
    """The rule of settings.json at one size. Both take each arm's times by seed, before
    without the fresh starts."""
    out = {}
    for arm in after:
        own = arms[arm]
        if any(len(x[arm]) != rule["seeds"] for x in (before, after) if arm in x):
            raise ValueError("MISMATCH number of seeds")
        if own["start"] == "fresh":
            out[arm] = dict(recovers=recovers(after[arm]))
            continue
        judged = sum(v is not None for v in before[f"{own['source']}-kept"].values()) > rule["most"]
        out[arm] = dict(control=bool(own.get("control")), judged=judged)
        if judged:
            out[arm].update(recovers=recovers(after[arm]), against={other: against(after[arm], after[other]) for other in others(arm)})
            if own.get("words"):
                out[arm]["enough"] = enough(out[arm]["recovers"], out[arm]["against"][f"{own['source']}-fresh"])
    kept = out["found-kept"].get("against", {})
    out["garbage collection"] = collection(kept.get("found-fresh"), kept.get(rule["deleted"]))
    return out


def verdict(rows):
    out = {}
    for n in study.sizes:
        own = defaultdict(dict), defaultdict(dict)
        for r in rows:
            if r["drawers"] == n:
                own[1][r["arm"]][r["seed"]] = r[rule["grid"]]
                if arms[r["arm"]]["start"] != "fresh":
                    own[0][r["arm"]][r["seed"]] = r[f"before_{rule['grid']}"]
        out[str(n)] = decide(*own)
    return out


def build(runs):
    order = list(arms)
    rows = [seed_row(n, seed, arm, r) for (n, seed, arm), r in runs.items()]
    rows.sort(key=lambda r: (r["drawers"], order.index(r["arm"]), r["seed"]))
    groups = defaultdict(list)
    for r in rows:
        groups[r["drawers"], r["arm"]].append(r)
    pairs = [row for n in study.sizes for row in pair_rows(n, [r for r in rows if r["drawers"] == n])]
    return dict(seeds=rows, table=[summarise(own) for own in groups.values()], pairs=pairs)


def write(name, rows):
    fields = dict.fromkeys(k for r in rows for k in r)
    with e2["output"](study.root / name) as f:
        writer = csv.DictWriter(f, fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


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
    judged = verdict(out["seeds"]) if phase == "series" else None
    for name, rows in out.items():
        write(f"{'trial-' if phase == 'trial' else ''}{name}.csv", rows)
    if judged:
        study.save(study.root / "verdict.json", judged)
        print(judged, flush=True)


if __name__ == "__main__":
    main()
