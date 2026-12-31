"""Write the tables of runs/e2-wrong from its records. No learner runs.

Read the fixed records that study.py names, and for the rate of natural mistakes the records of
the studies in settings.json. Write fixed paths in runs/e2-wrong only, under the rules at the head
of runs/e2-fresh/study.py. Nothing is written unless every run is there, on the one stream of its
seed and from one program, and settings.json was the same at every record's commit as it is now.

cases.csv has a row for each run with a mistake. table.csv has one for each group of them, at each
size and arm. costs.csv says what a run takes, by size and arm, with a mistake and without.
natural.csv lists the wrong pulls that recorded items chose by themselves, and
rates.json says how often they come and what follows for two mistakes on one sticking drawer.
"""
from bisect import bisect_right
from collections import defaultdict
import csv
from functools import cache
import hashlib
import json
from math import inf
from pathlib import Path
from statistics import geometric_mean, mean, median
import subprocess

import study
from study import fresh, part, settings


def whole(path, command, sha=None):
    record = fresh.load(path)
    if record is None or not fresh.matches(record, record["program"], command, sha or record["sha256"]):
        raise ValueError(f"MISMATCH record {path}")
    return record


def collect():
    """Every stream's runs without a mistake by arm, and its runs with one, after checking them all."""
    out, records = {}, []
    for n, seed in study.streams():
        records.append(whole(study.root / f"{n}-{seed}" / "stream.json", fresh.generator(n, seed)))
        sha = records[-1]["sha256"]

        def result(arm, case=None):
            records.append(whole(study.path(n, seed, arm, case), study.command(n, seed, arm, case), sha))
            return records[-1]["result"]
        plain = {arm: result(arm) for arm in study.arms}
        out[n, seed] = plain, [(arm, case, result(arm, case)) for case in study.planted(n, seed) for arm in study.arms]
    if len({r["program"] for r in records}) != 1:
        raise ValueError("MISMATCH programs")
    path = study.root / "settings.json"
    for commit in {r["commit"] for r in records}:
        if subprocess.run(["git", "show", f"{commit}:{path}"], capture_output=True).stdout != path.read_bytes():
            raise ValueError(f"MISMATCH settings at {commit}")
    return out


@cache
def pulls(n, seed, host):
    """The steps at which a handle is pulled."""
    data = subprocess.check_output(fresh.generator(n, seed))
    whole(study.root / f"{n}-{seed}" / "stream.json", fresh.generator(n, seed), hashlib.sha256(data).hexdigest())
    return [at for at, pair in enumerate(data) if pair // 2 == host]


def look(n, seed, host, born):
    """The step of an item's first look, at its 1,024th label."""
    own = pulls(n, seed, host)
    return own[bisect_right(own, born) + 1023]


def looked(n, seed, r, wrong=()):
    """Every item that looked, by the place of its cause: look, handle, admission and end. The
    record has no look of an item that went by a later one. If that item did not err on purpose,
    its look is counted from the stream."""
    out = defaultdict(list)
    for v in r["items"]:
        if v["looked"] is not None:
            out[part(n, v["host"])[0]].append((v["looked"], v["host"], v["born"], inf))
    looks = {(m["host"], m["born"]): m["looked"] for m in wrong}
    for at, host, born, by in r["removals"]:
        if by is None:
            first = looks[host, born] if (host, born) in looks else look(n, seed, host, born)
            out[part(n, host)[0]].append((first, host, born, at))
    return {cause: sorted(own) for cause, own in out.items()}


def without(own, start, end):
    """For how many pulls from start to end no item of a cause has looked, or None if none has at the end."""
    out, at = 0, start
    for first, _, _, gone in own:
        out += max(0, first - at)
        at = max(at, gone)
    return None if at < end else out


def average(blocks, value):
    """An estimate of the mean over the stream from its scored blocks, by the trapezoid rule from the
    first block to the last."""
    pairs = list(zip(blocks, blocks[1:]))
    return sum((b[0] - a[0])*(value(a) + value(b))/2 for a, b in pairs)/(blocks[-1][0] - blocks[0][0])


def stretch(r):
    """The scored blocks in order of time. The last one can start where a check does."""
    return r["blocks"] + ([r["final"]] if r["final"][0] > r["blocks"][-1][0] else [])


def case_row(n, seed, arm, case, r, plain, m=None):
    """One run beside the run without its mistakes. The times are those of the cause that the last
    mistake names. m is the case as study.possible has it, for a single mistake."""
    target, kind = part(n, case[-1]["pull"])
    served, before = looked(n, seed, r, case), looked(n, seed, plain)
    base, first = before[target][0], next(iter(served.get(target, [])), None)
    left = [c for c in before if not any(end == inf for *_, end in served.get(c, []))]
    row = dict(drawers=n, seed=seed, set=study.sets[seed], arm=arm, case=study.group(m) if m else "two", kind=kind,
               erring=" ".join(str(v["host"]) for v in case), at=case[-1]["looked"], pull=" ".join(str(v["pull"]) for v in case),
               lost=target in left, others_lost=len([c for c in left if c != target]), item_without=base[1], ready_without=base[0],
               item=first and first[1], ready=first and first[0], wait=first and first[0] - base[0])
    row["by"] = None if first is None else "named" if first[1] in {v["pull"] for v in case} else "same" if first[1] == base[1] else "another"
    row["removed_there"] = sum(at == v["looked"] and host == v["pull"] for v in case for at, host, _, by in r["removals"] if by is not None)
    row["silenced"] = sum(r["silenced_by_host"][v["pull"]] for v in case)
    gone = {(host, born): at for at, host, born, by in r["removals"] if by is None}
    ends = [gone.get((v["host"], v["born"])) for v in case]
    row["went"] = sum(e is not None for e in ends)
    row["others_went"] = len(gone) - row["went"]
    if not m:
        ends = [None]
    if ends[0] is not None:
        row.update(went_after=ends[0] - case[0]["looked"], gap=without(served[part(n, case[0]["host"])[0]], ends[0], 65536*n))
    own, old = stretch(r), stretch(plain)
    places = [part(n, v["host"])[0] for v in case] + [target]
    row.update(mean_error=average(own, lambda b: b[1]), mean_ratio=average(own, lambda b: b[1])/average(old, lambda b: b[1]),
               end_ratio=r["final"][1]/plain["final"][1], arrival=r["fine"], arrival_without=plain["fine"],
               named_error=average(own, lambda b: b[2][-1]) - average(old, lambda b: b[2][target]),
               erring_error=average(own, lambda b: b[2][0]) - average(old, lambda b: b[2][places[0]]))
    return row


def costs():
    """The mean of each scalar, and the highest peak heap, over the runs that study.py repeats for them."""
    groups, programs, out = defaultdict(list), set(), []
    for n, seed, arm, case in study.sample():
        old = fresh.load(study.path(n, seed, arm, case))
        record = whole(study.path(n, seed, arm, case, True), study.command(n, seed, arm, case), old["sha256"])
        if record["result"]["whole"] != old["result"]["whole"]:
            raise ValueError(f"MISMATCH a repeated run of {n} {seed} {arm}")
        programs.add(record["program"])
        groups[n, arm, case is not None].append(record["result"])
    if len(programs) != 1:
        raise ValueError("MISMATCH programs of the repeated runs")
    for (n, arm, wrong), own in sorted(groups.items()):
        out.append(dict(drawers=n, arm=arm, mistake=wrong, runs=len(own), **{k: mean(r[k] for r in own) for k in study.scalars},
                        peak_heap_most=max(r["peak_heap_bytes"] for r in own)))
    return out


def spread(name, values):
    own = [inf if v is None else v for v in values]
    return {f"{name}_{k}": None if f(own) == inf else f(own) for k, f in (("least", min), ("median", median), ("most", max))}


def summary(own, possible):
    """A group of cases. A miss counts as later than any time."""
    first = own[0]
    out = {k: first[k] for k in ("drawers", "set", "arm", "case")}
    out.update(possible=possible, planted=len(own), lost=sum(r["lost"] for r in own), others_lost=sum(r["others_lost"] for r in own),
               **spread("wait", [r["wait"] for r in own]))
    out.update({f"by_{k}": sum(r["by"] == k for r in own) for k in ("named", "same", "another")})
    out.update(removed_there=sum(r["removed_there"] for r in own), went=sum(r["went"] for r in own), others_went=sum(r["others_went"] for r in own))
    if any("gap" in r for r in own):
        out.update(spread("gap", [r["gap"] for r in own if "gap" in r]))
    out.update({k: geometric_mean(r[k] for r in own) for k in ("mean_ratio", "end_ratio")}, mean_ratio_most=max(r["mean_ratio"] for r in own))
    late = [(inf if r["arrival"] is None else r["arrival"], inf if r["arrival_without"] is None else r["arrival_without"]) for r in own]
    out.update(arrived=sum(a < inf for a, _ in late), later=sum(a > b for a, b in late), sooner=sum(a < b for a, b in late))
    return out


def natural():
    """Each first look by today's rule at an unchanged workshop in the records, once, whatever arm
    made it, and the pulls it took for its own by mistake. A receipt names a record and has no items."""
    looks = {}
    for name in settings["rates"]:
        for path in sorted(Path("runs", name).rglob("*.json")):
            record = json.loads(path.read_text())
            words, r = record.get("command") or [], record.get("result") if isinstance(record, dict) else None
            if not isinstance(r, dict) or not {"group=evidence:0.001:A/8", "look=1024"} <= set(words) or words[2] != "4" or any(
                    w.startswith("change=") for w in words) or "repeats" in r:
                continue
            for v in r["items"]:
                if v["looked"] is not None and v["true"]:
                    if set(v["true"]) - set(v["selected"]):
                        raise ValueError(f"MISMATCH a missed pull in {path}")
                    looks[int(words[1]), int(words[3]), v["host"], v["looked"]] = sorted(set(v["selected"]) - set(v["true"]))
    rows = [dict(drawers=n, seed=seed, host=host, looked=at, pull=pull, kind=part(n, host)[1], named=part(n, pull)[1])
            for (n, seed, host, at), wrong in sorted(looks.items()) for pull in wrong]
    rates = {}
    for n in sorted({key[0] for key in looks}):
        own = {key: wrong for key, wrong in looks.items() if key[0] == n}
        foreign = sum(2*n - (8 if part(n, key[2])[1] == "convention" else 2) for key in own)
        count, causes = sum(map(len, own.values())), 3*n//8
        rate = count/foreign
        # An estimate, not a bound: every foreign pull is as likely as any other, mistakes are
        # independent, and the item of every other cause may name either handle.
        rates[n] = dict(looks=len(own), wrong=count, most_in_one_look=max(map(len, own.values())), rate=rate,
                        two=n//4*((causes - 1)*rate)**2)
    return rows, rates


def write(name, rows):
    fields = dict.fromkeys(k for r in rows for k in r)
    with fresh.e2["output"](study.root / name) as f:
        writer = csv.DictWriter(f, fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main():
    runs, rows, possible = collect(), [], defaultdict(int)
    for (n, seed), (plain, own) in runs.items():
        every = {(m["host"], m["pull"]): m for m in study.possible(n, plain["kept"])}
        for m in every.values():
            possible[n, study.sets[seed], study.group(m)] += 1
        for arm, case, r in own:
            rows.append(case_row(n, seed, arm, case, r, plain[arm], every[case[0]["host"], case[0]["pull"]] if len(case) == 1 else None))
    groups = defaultdict(list)
    for r in rows:
        groups[r["drawers"], r["set"], r["arm"], r["case"]].append(r)
    table = [summary(own, possible.get((n, name, case))) for (n, name, arm, case), own in sorted(groups.items())]
    wrong, rates = natural()
    for n in study.sizes:
        # Of all pulls of other causes and coins at the looks of a stream, how many can matter.
        count = sum(size == n for size, _ in runs)
        own = {(name, case): k for (size, name, case), k in possible.items() if size == n}
        rates[n].update(streams=count, foreign=count*(n//8*(2*n - 8) + n//4*(2*n - 2)), possible=sum(own.values()),
                        serving=sum(k for (_, case), k in own.items() if "serving" in case))
    write("cases.csv", rows)
    write("table.csv", table)
    write("natural.csv", wrong)
    write("costs.csv", costs())
    fresh.save(study.root / "rates.json", rates)
    for r in table:
        print(*(f"{k} {v:.4g}" if isinstance(v, float) else f"{k} {v}" for k, v in r.items() if k not in ("others_lost",)))
    print(json.dumps(rates, indent=1))


if __name__ == "__main__":
    main()
