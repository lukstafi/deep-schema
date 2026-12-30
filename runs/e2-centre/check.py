"""Check the records and tables in runs/e2-centre without study.py or tables.py.

Make each stream again and compare its digest. Compute lengths.csv, the errors and counts of
seeds.csv and verdict.json from the saved blocks, events and items. Hold the items of the two steps
against each other. Learn the heads again with exact beliefs at 16 drawers, in plain code and with
either step, and compare every block of the doubling grid. Compute predicted.csv from a product over
the labels where tables.py follows the weights. Do the same for cells.csv, cells-climb.csv and
cells.json from the runs of the trained cells, and hold the receipts of their replays to the records.

What the found items and the cells did has no second learner here. Their heads are checked only by the tests of
lib/workshop_heads.ml and by the fact that both steps see the same items. Reads fixed records and
writes nothing. Runs only the generator built in this checkout.
"""
from concurrent.futures import ProcessPoolExecutor
import csv
import hashlib
import json
from math import exp, isclose, log, prod
from pathlib import Path
import runpy
from statistics import stdev
import subprocess

root, block, seeds = Path("runs/e2-centre"), 10000, (20031, 20032, 20033)
fresh, look = runpy.run_path("runs/e2-fresh/check.py"), runpy.run_path("runs/e2-look/check.py")
cause, kinds, arrives, doubling, generator = (fresh[k] for k in ("cause", "kinds", "arrives", "doubling", "generator"))
sources, pin = ("oracle", "supplied", "first-half", "found-wide"), look["pins"]()
length = {16: 1048576, 64: 4194304, 256: 67108864}


def where(n, seed, source, step):
    if step == "centred":
        return root / f"{n}-{seed}" / f"{source}-{step}.json"
    if n == 256:
        return Path("runs/e2-look") / str(seed) / f"{source}.json"
    return Path("runs/e2-copies/trial" if source == "first-half" else "runs/e2-fresh/trial") / f"{n}-{seed}" / f"{source}.json"


def words(n, source, step):
    own = look["words"](n, {"first-half": "found-half"}.get(source, source))
    return [*own, *(["copies=first"] if source == "first-half" else []), *(["step=centred"] if step == "centred" else [])]


def group(n, d):
    """The mean error of each kind over its causes, or over single pulls for a coin."""
    out = {}
    for k in ("convention", "sticking", "coin"):
        own = [v for v, kind in zip(d, kinds(n), strict=True) if kind == k]
        out[k] = sum(own)/len(own)
    return out


def counted(n, r, end):
    total, first, ready, seen, copies, coins, born = n//8 + n//4, {}, {}, set(), 0, 0, set()
    for at, host, *_ in r["growth"]["events"]:
        if at > end:
            continue
        part = cause(n, host)
        born |= {at} - {0}
        coins += part is None
        copies += part in seen
        if part is not None:
            seen.add(part)
            first.setdefault(part, at)
    for v in r["items"]:
        part = cause(n, v["host"])
        if part is not None and v["looked"] is not None and v["looked"] <= end:
            ready[part] = min(v["looked"], ready.get(part, end))
    gone = [v for v in r.get("removals", []) if v[0] <= end]
    return dict(made=sum(e[0] <= end for e in r["growth"]["events"]), copies_made=copies, coin_items=coins, removed=len(gone),
                wrongly_removed=sum(cause(n, host) is None or cause(n, host) != cause(n, by) for _, host, _, by in gone),
                missed=total - len(first), not_ready=total - len(ready), all_made_at=max(first.values()) if len(first) == total else None,
                all_ready_at=max(ready.values()) if len(ready) == total else None, admission_steps=len(born), last_admission=max(born, default=None))


def same(row, expected, name):
    for k, v in expected.items():
        text = row[k]
        if not (text == "" if v is None else isclose(float(text), v, rel_tol=1e-9, abs_tol=1e-15)):
            raise ValueError(f"MISMATCH {k} of {name}: {text}, {v}")


def relearn(seed, step, records):
    """Exact beliefs at 16 drawers. One belief for each cause, that a certain handle opens: the second
    handle of a convention's first drawer, as the learner's filter has it. Centred heads would
    answer the same with the first one. Heads with today's step would not."""
    n, data = 16, subprocess.check_output([generator, "--generate", "16", "4", str(seed), str(length[16])])
    record = records[n, seed, "oracle", step]
    hosts = [next(a for a in range(2*n) if cause(n, a) == c) + (c < n//8) for c in range(n//8 + n//4)]
    of = [cause(n, a) for a in range(2*n)]
    sticks = [h >= n for h in hosts]
    flips = [of[a] is not None and a < n and (a ^ a >> 1 ^ hosts[of[a]] ^ hosts[of[a]] >> 1) & 1 for a in range(2*n)]
    belief = [1. if s else .5 for s in sticks]
    weights, pulls, means = [[.5] + [0.]*len(hosts) for _ in of], [0]*(2*n), [0.]*len(hosts)
    blocks = {b[0]: b[1] for b in doubling(record["blocks"])}
    sums = dict.fromkeys(blocks, 0.)

    def move(pair):
        action, c = pair >> 1, of[pair >> 1]
        if c is not None:
            belief[c] = 0. if sticks[c] else float((pair & 1) != flips[action])
        for i, b in enumerate(belief):
            belief[i] = b + (1 - b)/n if sticks[i] else b + .16/n*(1 - 2*b)

    move(data[0])
    for t in range(1, len(data)):
        pair, at = data[t], t - 1
        due = [start for start in blocks if start <= at < start + block]
        if due:
            missed = 0.
            for a, w in enumerate(weights):
                c = of[a]
                truth = .5 if c is None else 1 - belief[c] if flips[a] else belief[c]
                missed += (w[0] + sum(u*b for u, b in zip(w[1:], belief)) - truth)**2
            for start in due:
                sums[start] += missed/len(weights)
        action, w = pair >> 1, weights[pair >> 1]
        pulls[action] += 1
        error = (pair & 1) - w[0] - sum(u*b for u, b in zip(w[1:], belief))
        rate = .1/(1 + pulls[action]/1000)
        if step == "centred":
            # The weights here belong to the centred inputs, so the bias has to follow the means.
            means = [m + (b - m)/t for m, b in zip(means, belief)]
            level = w[0] + sum(u*m for u, m in zip(w[1:], means))
            d = [b - m for m, b in zip(means, belief)]
            part = rate/(1 + sum(v*v for v in d))*error
            w[1:] = [u + part*v for u, v in zip(w[1:], d)]
            w[0] = level + part - sum(u*m for u, m in zip(w[1:], means))
        else:
            part = rate/(1 + sum(b*b for b in belief))*error
            w[0] += part
            w[1:] = [u + part*b for u, b in zip(w[1:], belief)]
        move(pair)
    for start, total in sums.items():
        if not isclose(total/block, blocks[start], rel_tol=1e-6):
            raise ValueError(f"MISMATCH heads learned again, {seed} {step} at {start}: {total/block}, {blocks[start]}")
    return f"heads {seed} {step}: {len(sums)} blocks"


def alone(n, kind, step, labels, late):
    """Centred, a weight shrinks by its own factor at each label, and so does the answer's distance
    at the mean input. Today's step is checked in runs/e2-look, so only the centred rows are here."""
    p = 1/n
    closed, square = p*(1 - p)/(1 - (1 - p)**2), p*(1 - p)**2/(1 - (1 - p)**3)
    r = (1 - .32/n)**2
    v = dict(convention=4/n*r/(1 - (1 - 4/n)*r)/4, sticking=square - closed**2)
    size = 1 + n/8*v["convention"] + n/4*v["sticking"]
    out = []
    for most in labels:
        rates = [.1/(1 + k/1000)/size for k in range(late + 1, most + 1)]
        start = 0 if kind == "convention" else .5 - closed
        out.append(v[kind]*prod(1 - g*v[kind] for g in rates)**2 + (start*prod(1 - g for g in rates))**2)
    return out


def taken_up(n, kind, step):
    """The share of a new item's weight after 512 labels, with one number for every weight."""
    p, r = 1/n, (1 - .32/n)**2
    closed, square = p*(1 - p)/(1 - (1 - p)**2), p*(1 - p)**2/(1 - (1 - p)**3)
    bit = 4/n*r/(1 - (1 - 4/n)*r)/4
    m = [1.] + [.5]*(n//8) + [1 - closed]*(n//4)
    v = [0.] + [bit]*(n//8) + [square - closed**2]*(n//4)
    own = 1 if kind == "convention" else 1 + n//8
    lack = [0.]*len(m)
    lack[own], lack[0] = 1., -m[own]
    size = 1 + sum(v) + (sum(a*a for a in m[1:]) if step == "today" else 0)
    for k in range(1, 513):
        off = sum(a*e for a, e in zip(m, lack)) if step == "today" else 0
        lack = [e - .1/(1 + k/1000)/size*(b*e + a*off) for e, a, b in zip(lack, m, v)]
    return 1 - lack[own]


def geometric(ratios):
    return prod(ratios)**(1/len(ratios))


def middle(times):
    return sorted(times)[len(times)//2] if len(times) == 3 else None


def verdicts(records):
    """The rules of settings.json, written again. With an arrival missing a median is no plain one,
    so no_worse then asks for a look by hand."""
    out = {}
    if (256, 20031, "oracle", "centred") in records:
        new, old = ([records[256, s, "oracle", step] for s in seeds] for step in ("centred", "today"))
        ratio = sum(r["final"][1] for r in new)/sum(r["final"][1] for r in old)
        out["exact"] = ratio <= .5 and all(b[1] < pin[256] for r in new for b in doubling(r["blocks"]) if b[0] >= 16384000)
    if (256, 20031, "supplied", "centred") in records:
        out["handed"] = sum(records[256, s, "supplied", "centred"]["T"] is not None for s in seeds) >= 2
    if (64, 20031, "supplied", "centred") in records:
        fine = True
        for n in (16, 64):
            for source in sources[1:]:
                new, old = ([records[n, s, source, step] for s in seeds] for step in ("centred", "today"))
                for grid in ("T", "fine"):
                    times = [[r[grid] for r in own if r[grid] is not None] for own in (new, old)]
                    if min(map(len, times)) < 3:
                        raise ValueError(f"MISMATCH a miss of {source} at {n}, judge it by hand")
                    fine &= middle(times[0]) <= middle(times[1])
                fine &= geometric([a["final"][1]/b["final"][1] for a, b in zip(new, old)]) <= 1.1
                fine &= geometric([a["selection"]/b["selection"] for a, b in zip(new, old)]) <= 1.1
        out["no_worse"] = fine
    return out


def cell_place(n, seed, source, step):
    """Where a run of a cell must be. Today's step has its records in three places."""
    if step == "today" and n == 16:
        return where(n, seed, source, step)
    if step == "today" and seed == seeds[0]:
        return Path(f"runs/e2/development/64-4-{seed}/q1-{source}-fixed-visits-pair-{dict(trace=24, gru=.1)[source]}.json")
    return root / "cells" / f"{n}-{seed}" / f"{source}-{step}.json"


def cell_runs():
    """The runs of the trained cells, each under the command it must have, and what each stream or
    part of one hashed to."""
    records, programs, hashes = {}, set(), {}
    for n in (16, 64):
        for seed in seeds:
            for source in ("trace", "gru"):
                for step in ("today", "centred"):
                    path = cell_place(n, seed, source, step)
                    record = json.loads(path.read_text())
                    r = record["result"]
                    if record["command"] != [generator, str(n), "4", str(seed), str(length[n]), *words(n, source, step)]:
                        raise ValueError(f"MISMATCH command of {path}")
                    if (r["failed"], r["head_updates"], r["source_updates"]) != (None, length[n], length[n]):
                        raise ValueError(f"MISMATCH an unfinished run {path}")
                    if root in path.parents:
                        programs.add(record["program"])
                    # The records of runs/e2 have the learner's own digest alone.
                    if "sha256" in record:
                        hashes[path] = (n, seed, length[n]), record["sha256"]
                    records[n, seed, source, step] = r
    replays = [(n, s, c) for c in ("trace", "gru") for n, own in ((16, seeds), (64, seeds[:1])) for s in own]
    if {p.stem for p in (root / "cells/replay").glob("*.json")} != {f"{n}-{s}-{c}" for n, s, c in replays}:
        raise ValueError("MISMATCH replays of the cells")
    for n, seed, source in replays:
        path, there = root / "cells/replay" / f"{n}-{seed}-{source}.json", cell_place(n, seed, source, "today")
        record, steps = json.loads(path.read_text()), 524288 if (n, source) == (64, "gru") else length[n]
        if (record["result"]["repeats"], record["result"]["pulls"], record["command"]) != (
                str(there), steps, [generator, str(n), "4", str(seed), str(steps), *words(n, source, "today")]):
            raise ValueError(f"MISMATCH replay of another run {path}")
        programs.add(record["program"])
        hashes[path] = (n, seed, steps), record["sha256"]
        old = json.loads(there.read_text())["result"]
        plain = {k: v for k, v in old.items() if k not in ("ocaml", "host_id", "processor_seconds", "steps_per_second", "peak_heap_bytes")}
        if record["result"]["plain"] != hashlib.sha256(json.dumps(plain, sort_keys=True).encode()).hexdigest():
            raise ValueError(f"MISMATCH receipt {path}")
    if len(programs) != 1:
        raise ValueError("MISMATCH programs of the cells")
    return records, hashes


def within_twice(cell, handed):
    """Whether the cell's median arrival is at most twice the handed items', where both arrive on two
    streams or three."""
    cell, handed = (sorted(t for t in own if t is not None) for own in (cell, handed))
    if min(len(cell), len(handed)) < 2:
        return None
    a, b = (own[len(own)//2] + own[~(len(own)//2)] for own in (cell, handed))
    return a <= 2*b


def cell_verdicts(records, handed):
    """The rule for the cells, written again."""
    fresh_rows, out = list(csv.DictReader(open("runs/e2-fresh/seeds.csv", newline=""))), {}
    for n in (16, 64):
        for source in ("trace", "gru"):
            old, new = ([records[n, s, source, step] for s in seeds] for step in ("today", "centred"))
            errors = [log(float(r["second_half"])) for r in fresh_rows if r["drawers"] == str(n) and r["arm"] == source]
            room = max(log(1.1), 2*stdev(errors)*(2/3)**.5)
            moved = [log(b["selection"]) - log(a["selection"]) for a, b in zip(old, new)]
            last = sum(log(b["final"][1]) - log(a["final"][1]) for a, b in zip(old, new))/3
            ratio = sum(moved)/3
            came = [sum(arrives(doubling(r["blocks"]), pin[n]) is not None for r in own) for own in (old, new)]
            says = "no clear difference"
            if ratio <= -room and all(m < 0 for m in moved) and last < 0 and came[1] >= came[0]:
                says = "gain"
            if ratio >= room and all(m > 0 for m in moved) and last > 0:
                says = "loss"
            own = out[f"{n} {source}"] = dict(
                says=says, second_half=exp(ratio), final=exp(last), factor=exp(room), chance=exp(2*stdev(errors)*(2/3)**.5),
                by_seed=[exp(m) for m in moved], arrivals=dict(today=[r["T"] for r in old], centred=[r["T"] for r in new]))
            if n == 64:
                own["over_target"] = [r["final"][1]/float(pin[n]) for r in new]
                own["arrival"] = {0: "none", 1: "one"}.get(came[1], "most")
                own["within_twice"] = within_twice([arrives(doubling(r["blocks"]), pin[n]) for r in new], handed)
    return out


def check_cells(made, handed):
    records, hashes = cell_runs()
    for path, ((n, seed, steps), sha) in hashes.items():
        own = made[n, seed][0] if steps == length[n] else digest((n, seed), steps)[1]
        if own != sha:
            raise ValueError(f"MISMATCH hash of the stream of {path}")
    for (n, seed, source, step), r in records.items():
        if made[n, seed][1] != r["stream_digest"]:
            raise ValueError(f"MISMATCH stream of {n}-{seed} {source} {step}")
        if r["T"] != arrives(doubling(r["blocks"]), pin[n]):
            raise ValueError(f"MISMATCH arrival of {n}-{seed} {source} {step}")
    want = set(records)
    for row in rows("cells"):
        key = n, seed, source, step = int(row["drawers"]), int(row["seed"]), row["source"], row["step"]
        want.remove(key)
        r = records[key]
        same(row, dict(T=r["T"], fine=arrives(r["blocks"], pin[n]), D=r["final"][1], second_half=r["selection"], over_target=r["final"][1]/float(pin[n]),
                       sticking_learned=sum(kind == "sticking" and d < .04 for kind, d in zip(kinds(n), r["final"][6])),
                       processor_seconds=r["processor_seconds"], **group(n, r["final"][6])), f"cells {key}")
    climb = {(*key, b[0]): b for key, r in records.items() for b in doubling(r["blocks"])}
    for row in rows("cells-climb"):
        key = int(row["drawers"]), int(row["seed"]), row["source"], row["step"], int(row["check"])
        b = climb.pop(key)
        same(row, dict(D=b[1], **group(key[0], b[6])), f"cells-climb {key}")
    if want or climb:
        raise ValueError(f"MISMATCH rows of the cells: {want} {list(climb)[:3]}")
    saved = json.loads((root / "cells.json").read_text())
    for name, own in cell_verdicts(records, handed).items():
        if saved[name].keys() != own.keys():
            raise ValueError(f"MISMATCH fields of cells {name}")
        for k, v in own.items():
            numbers = v if isinstance(v, list) else [v]
            told = saved[name][k] if isinstance(v, list) else [saved[name][k]]
            if not (len(told) == len(numbers) and all(isclose(a, b, rel_tol=1e-9) for a, b in zip(told, numbers))
                    if type(numbers[0]) is float else saved[name][k] == v):
                raise ValueError(f"MISMATCH {k} of cells {name}: {saved[name][k]}, {v}")
    return f"{len(records)} runs of the cells and their verdict hold"


def digest(job, steps=None):
    n, seed = job
    data = subprocess.check_output([generator, "--generate", str(n), "4", str(seed), str(steps or length[n])])
    return job, hashlib.sha256(data).hexdigest(), hashlib.md5(data).hexdigest()


def rows(name):
    with open(root / f"{name}.csv", newline="") as f:
        return list(csv.DictReader(f))


def main():
    records, programs = {}, set()
    for n in length:
        for seed in seeds:
            for source in sources:
                for step in ("today", "centred"):
                    path = where(n, seed, source, step)
                    if path.exists():
                        record = json.loads(path.read_text())
                        if record["command"] != [generator, str(n), "4", str(seed), str(length[n]), *words(n, source, step)]:
                            raise ValueError(f"MISMATCH command of {path}")
                        records[n, seed, source, step] = record["result"] | dict(sha256=record["sha256"])
                        if root in path.parents:
                            programs.add(record["program"])
    for path in (root / "replay").glob("*.json"):
        programs.add(json.loads(path.read_text())["program"])
    if len(programs) != 1:
        raise ValueError("MISMATCH programs")
    with ProcessPoolExecutor(max_workers=3) as pool:
        # The long streams first, then the heads.
        digests = [pool.submit(digest, (n, seed)) for n in (256, 64, 16) for seed in seeds]
        again = [pool.submit(relearn, seed, step, {k: v for k, v in records.items() if k[0] == 16 and k[2] == "oracle"})
                 for seed in seeds for step in ("centred", "today") if (16, seed, "oracle", step) in records]
        made = {job: own for job, *own in (f.result() for f in digests)}
        for f in again:
            print(f.result(), flush=True)
    for (n, seed, source, step), r in records.items():
        if made[n, seed] != [r["sha256"], r["stream_digest"]]:
            raise ValueError(f"MISMATCH stream of {n}-{seed} {source} {step}")
        other = records.get((n, seed, source, "today"))
        if source != "oracle" and step == "centred" and other:
            for k in ("items", "growth", "removals", "silenced_by_host"):
                if r.get(k) != other.get(k):
                    raise ValueError(f"MISMATCH {k} under the two steps, {n}-{seed} {source}")
            if [b[7] for b in r["blocks"]] != [b[7] for b in other["blocks"]]:
                raise ValueError(f"MISMATCH errors of items under the two steps, {n}-{seed} {source}")
    want = {(n, seed, source, step, 65536*n*k) for n, seed, source, step in records for k in ((1, 2, 4) if n == 256 else (1,))}
    for row in rows("lengths"):
        key = n, seed, source, step, end = int(row["drawers"]), int(row["seed"]), row["source"], row["step"], int(row["pulls"])
        want.remove(key)
        r = records[key[:4]]
        blocks = [b for b in r["blocks"] if b[0] + block <= end]
        last = doubling(blocks)[-1]
        same(row, dict(T=arrives(doubling(blocks), pin[n]), fine=arrives(blocks, pin[n]), check=last[0], D=last[1], below=int(last[1] < pin[n]),
                       **group(n, last[6]), **(counted(n, r, end) if source != "oracle" else {})), f"lengths {key}")
    if want:
        raise ValueError(f"MISMATCH rows of lengths: {want}")
    want = set(records)
    for row in rows("seeds"):
        key = n, seed, source, step = int(row["drawers"]), int(row["seed"]), row["source"], row["step"]
        want.remove(key)
        r = records[key]
        at = sorted({e[0] for e in r["growth"]["events"]}) if source != "oracle" else []
        gaps = sorted(b - a for a, b in zip(at, at[1:]))
        if gaps:
            same(row, dict(gap=(gaps[len(gaps)//2] + gaps[~(len(gaps)//2)])/2), f"seeds {key}")
        same(row, dict(T=r["T"], fine=r["fine"], D=r["final"][1], second_half=r["selection"], processor_seconds=r["processor_seconds"],
                       **group(n, r["final"][6]), **(counted(n, r, length[n]) if source != "oracle" else {})), f"seeds {key}")
    if want:
        raise ValueError(f"MISMATCH rows of seeds: {want}")
    for row in rows("predicted"):
        if row["step"] == "centred":
            expected = alone(256, row["kind"], "centred", [int(row["check"])//512], int(row["wait"])//512)[0]
            if not isclose(expected, float(row["step_alone"]), rel_tol=1e-6, abs_tol=1e-12):
                raise ValueError(f"MISMATCH predicted {row}: {expected}")
    for row in rows("window"):
        same(row, {k: taken_up(int(row["drawers"]), k, row["step"]) for k in ("convention", "sticking")}, "window")
    saved = json.loads((root / "verdict.json").read_text())
    if {k: v["yes"] for k, v in saved.items()} != verdicts(records):
        raise ValueError("MISMATCH verdict")
    print(check_cells(made, [records[64, seed, "supplied", "centred"]["T"] for seed in seeds]))
    print(f"{len(records)} runs, {len(rows('lengths'))} rows of lengths and the verdict hold")


if __name__ == "__main__":
    main()
