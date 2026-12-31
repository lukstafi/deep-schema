"""Write the tables and the verdict of runs/e2-search from its records and those of runs/e2-centre.
No learner runs.

Read the fixed records that study.py names and write fixed paths in runs/e2-search only, under the
rules at the head of study.py. A run that is not there has no row. An arm is judged only when it is
there on every seed.

seeds.csv has a row for each run and for each recorded run beside it, `recorded` in the column of
forms. At 256 a recorded run is cut at the length of the forms. Such a row has no figure of the
end: neither the last 10,000 pulls, nor the second half, nor counts that a record keeps for the
whole run alone. table.csv sums each figure up over the seeds. verdict.json is what the rule says.
"""
import csv
import importlib.util
from statistics import mean, median
import sys

from rule import judge
import study

# The tables of e2-centre import the study beside them under the name that this folder's has here.
sys.modules["study"] = study.centre
spec = importlib.util.spec_from_file_location("centre_tables", "runs/e2-centre/tables.py")
centre = importlib.util.module_from_spec(spec)
spec.loader.exec_module(centre)
sys.modules["study"] = study
fresh, seeds, big, block = study.fresh, study.seeds, study.big, study.centre.block
rule, lengths = study.settings["rule"], {**{n: (k,) for n, k in study.pulls.items()}, big: (study.pulls[big], study.long)}
keys = ("drawers", "seed", "source", "form", "pulls")


def crowd(r, end):
    """The most items at once. At one step items go before others come."""
    moves = sorted([(at, 1) for at, *_ in r["growth"]["events"] if at <= end] + [(v[0], -1) for v in r.get("removals", []) if v[0] <= end])
    there = most = 0
    for _, move in moves:
        there += move
        most = max(most, there)
    return most


def search(n, r, end):
    """When the causes of each kind got their first items, and which copies came before an item of
    their cause had looked. An item that has looked never goes, so the record has them all."""
    owner, causes = fresh.found.owners(n), centre.causes[n]
    kind, looks, first, early, late = [k for k, _ in centre.layout(n, 4)], {}, {}, 0, 0
    for v in r["items"]:
        if v["looked"] is not None:
            looks[owner[v["host"]]] = min(v["looked"], looks.get(owner[v["host"]], v["looked"]))
    for at, host, *_ in r["growth"]["events"]:
        cause = owner[host]
        if at > end or cause >= causes:
            continue
        if cause not in first:
            first[cause] = at
        elif cause in looks and at >= looks[cause]:
            late += 1
        else:
            early += 1
    out = dict(copies_before_look=early, copies_after_look=late, most_items=crowd(r, end))
    for k in centre.kinds[:2]:
        own = sorted(at for cause, at in first.items() if kind[cause] == k)
        out.update({f"{k}_first": own[0] if own else None, f"{k}_median": median(own) if own else None, f"{k}_last": own[-1] if own else None})
    times = sorted({at for at, *_ in r["growth"]["events"] if at <= end})
    return out | dict(gap=median(b - a for a, b in zip(times, times[1:])) if len(times) > 1 else None)


def row(n, seed, source, form, r, end):
    owner, pin, whole = fresh.found.owners(n), study.centre.pin(n), end == r["head_updates"]
    blocks = [b for b in r["blocks"] if b[0] + block <= end]
    coarse = study.centre.doubling(dict(blocks=blocks))
    made = centre.grown(n, r, end)
    # A coin's two handles share no hidden cause, so neither can be a copy of the other.
    gone = [(owner[host], owner[by]) for at, host, _, by in r.get("removals", []) if at <= end]
    made["wrongly_removed"] = sum(a != b or a >= centre.causes[n] for a, b in gone)
    chosen = [v for v in r["items"] if v["looked"] is not None]
    return dict(zip(keys, (n, seed, source, form, end)), T=study.centre.arrives(coarse, pin), fine=study.centre.arrives(blocks, pin),
                check=coarse[-1][0], check_D=coarse[-1][1], **centre.by_kind(n, coarse[-1]),
                D=r["final"][1] if whole else None, second_half=r["selection"] if whole else None, **made, **search(n, r, end),
                items=made["made"] - made["removed"],
                pulls_missed=sum(len(set(v["true"]) - set(v["selected"])) for v in chosen) if whole else None,
                pulls_added=sum(len(set(v["selected"]) - set(v["true"])) for v in chosen) if whole else None,
                asked=r["growth"]["asked"] if whole else None, refused=r["growth"]["refused"] if whole else None,
                silenced=sum(r.get("silenced_by_host", [])) if whole else None,
                test_initial=r["test_initial"], waiting_counters=r.get("waiting_counters", 0),
                processor_seconds=r["processor_seconds"] if whole else None)


def collect():
    """The rows by their keys. A recorded run has one for each length at which a form ran."""
    out = {}
    for n in (*study.small, big):
        for source in study.sources:
            for end in lengths[n]:
                there = {(seed, form): study.saved(n, seed, source, form, end) for form in study.forms for seed in seeds}
                there = {key: r for key, r in there.items() if r is not None}
                for seed in seeds if there else ():
                    old = study.centre.saved(n, seed, source, "centred")
                    out[n, seed, source, "recorded", end] = row(n, seed, source, "recorded", old, end)
                for (seed, form), r in there.items():
                    out[n, seed, source, form, end] = row(n, seed, source, form, r, end)
    return dict(sorted(out.items(), key=lambda own: (*own[0][:1], own[0][4], study.sources.index(own[0][2]), ["recorded", *study.forms].index(own[0][3]), own[0][1])))


def judged(rows, n, source, form):
    end = study.pulls[n]
    new, old = ([rows.get((n, seed, source, f, end)) for seed in seeds] for f in (form, "recorded"))
    return None if None in new else judge(rule, n, new, old)


def verdict(rows):
    out = dict(small={}, large={})
    for source in study.sources:
        out["small"][source] = {}
        for form in study.forms:
            own = {str(n): judged(rows, n, source, form) for n in study.small}
            if None not in own.values():
                out["small"][source][form] = dict(yes=all(v["yes"] for v in own.values()), **own)
            large = judged(rows, big, source, form)
            if large is not None:
                still = [seed for seed in seeds for r in [rows[big, seed, source, form, study.pulls[big]]] if r["not_ready"] or r["fine"] is None or r["T"] is None]
                out["large"].setdefault(source, {})[form] = dict(large, open=still)
    return out


def summed(rows):
    for arm in dict.fromkeys((k[0], *k[2:]) for k in rows):
        own = [r for k, r in rows.items() if (k[0], *k[2:]) == arm]
        for figure in own[0]:
            there = [r[figure] for r in own if r[figure] is not None]
            if figure not in keys and there:
                yield dict(drawers=arm[0], source=arm[1], form=arm[2], pulls=arm[3], figure=figure, streams=len(there), sum=sum(there), mean=mean(there),
                           least=min(there), median=median(there), most=max(there))


def write(name, rows):
    rows = list(rows)
    with fresh.e2["output"](study.root / f"{name}.csv") as f:
        out = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        out.writeheader()
        out.writerows(rows)
    print(name, len(rows), flush=True)


def main():
    rows = collect()
    write("seeds", rows.values())
    write("table", summed(rows))
    own = verdict(rows)
    fresh.save(study.root / "verdict.json", own)
    for name in ("small", "large"):
        for source, arms in own[name].items():
            for form, v in arms.items():
                print(name, source, form, "passes" if v["yes"] else "fails", {n: v[n]["fails"] for n in map(str, study.small)} if name == "small" else v["fails"], flush=True)


if __name__ == "__main__":
    main()
