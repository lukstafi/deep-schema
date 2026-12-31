"""Check the records, tables and verdict in runs/e2-search without study.py, tables.py or rule.py.

Make each stream again and compare its digests. Count items, copies, causes and times from the
saved events, find the arrivals from the saved errors, and rebuild every item's look from the
stream: from its admission for a form whose items watch, and from the first pull for one whose
handles do. Compute each figure of seeds.csv and table.csv, then the verdict from the rule's words.

What the learners answered has no second learner here. The receipts of the replays say that the
program is the one of runs/e2-centre where no form is asked for, and they are held against its
records. Hand checks of the forms are in test/test_growth.ml.

Reads fixed records and writes nothing. Runs only the generator built in this checkout.
"""
from concurrent.futures import ProcessPoolExecutor
import csv
import hashlib
import json
from pathlib import Path
import runpy
from statistics import mean, median
import subprocess
import sys

root, block, seeds = Path("runs/e2-search"), 10000, (20031, 20032, 20033)
centre, look = runpy.run_path("runs/e2-centre/check.py"), runpy.run_path("runs/e2-look/check.py")
fresh = runpy.run_path("runs/e2-fresh/check.py")
cause, arrives, doubling, compare, generator = (fresh[k] for k in ("cause", "arrives", "doubling", "compare", "generator"))
digest, volatile = (runpy.run_path("runs/e2-256/check.py")[k] for k in ("digest", "volatile"))
counted, group, pins = centre["counted"], centre["group"], look["pins"]()
sources, forms = ("first-half", "found-wide"), ("chosen", "waiting", "window")
full = {16: 1048576, 64: 4194304, 256: 67108864}
ends = {16: (1048576,), 64: (4194304,), 256: (33554432, 67108864)}


def words(n, source, form):
    own = " ".join(centre["words"](n, source, "centred"))
    if form == "window":
        own = own.replace("fits=restart", "fits=window")
    return [*own.split(), "evidence=chosen", *(["watch=waiting"] if form != "chosen" else [])]


def whole(path, command):
    own = json.loads(path.read_text())
    if own["command"] != command or own["checksum"] != digest({k: v for k, v in own["result"].items() if k not in volatile[2:]}):
        raise ValueError(f"MISMATCH command or checksum of {path}")
    return own


def figures(n, r, end):
    """The row of seeds.csv for a run, had it ended at that pull."""
    ended, blocks = end == r["head_updates"], [b for b in r["blocks"] if b[0] + block <= end]
    coarse = doubling(blocks)
    events = [e for e in r["growth"]["events"] if e[0] <= end]
    out = dict(counted(n, r, end), T=arrives(coarse, pins[n]), fine=arrives(blocks, pins[n]), check=coarse[-1][0], check_D=coarse[-1][1],
               **group(n, coarse[-1][6]), D=r["final"][1] if ended else None, second_half=r["selection"] if ended else None)
    ready = {}
    for v in r["items"]:
        ready.setdefault(cause(n, v["host"]), []).append(v["looked"])
    # Copies in the order of the events, which is that of the steps.
    copies, seen, first = dict(before=0, after=0), set(), dict(convention=[], sticking=[])
    for at, host, *_ in events:
        c = cause(n, host)
        if c is None:
            continue
        if c in seen:
            copies["after" if any(t is not None and t <= at for t in ready.get(c, [])) else "before"] += 1
        else:
            first["convention" if c < n//8 else "sticking"].append(at)
        seen.add(c)
    out.update(copies_before_look=copies["before"], copies_after_look=copies["after"])
    for kind, own in first.items():
        out.update({f"{kind}_first": min(own, default=None), f"{kind}_median": median(own) if own else None, f"{kind}_last": max(own, default=None)})
    # The places in use after each step at which something came or went. A removal comes first.
    gone, steps = [v[0] for v in r.get("removals", []) if v[0] <= end], sorted({e[0] for e in events})
    out["most_items"] = max(sum(e[0] <= at for e in events) - sum(g <= at for g in gone) for at in steps) if steps else 0
    out["gap"] = median(b - a for a, b in zip(steps, steps[1:])) if len(steps) > 1 else None
    out["items"] = len(events) - len(gone)
    chosen = [v for v in r["items"] if v["looked"] is not None]
    whole_only = dict(pulls_missed=sum(len({*v["true"]} - {*v["selected"]}) for v in chosen), pulls_added=sum(len({*v["selected"]} - {*v["true"]}) for v in chosen),
                      asked=sum(r["growth"]["requests_by_host"]), refused=sum(r["growth"]["refusals_by_host"]), silenced=sum(r.get("silenced_by_host", [])),
                      processor_seconds=r["processor_seconds"])
    out.update(whole_only if ended else dict.fromkeys(whole_only))
    if ended and (out["items"] != len(r["items"]) or (out["T"], out["fine"]) != (r["T"], r["fine"])):
        raise ValueError("MISMATCH items or arrival")
    return out | dict(test_initial=2*n*(7*2*n + 3), waiting_counters=r.get("waiting_counters", 0))


def watched(data, n, item, form, known):
    """The look of an item, again from the stream. A handle that watches while it waits starts at the
    first pull that anyone learns from, and its item learns from every label after its admission.
    What a handle sees from a pull on is the same in every run on the stream, so it is kept in known."""
    start = item["host"], item["born"] if form in ("recorded", "chosen") else 0
    if start not in known:
        known[start] = look["rebuild"](data, dict(drawers=n, host=start[0], born=start[1]), "evidence:0.001:A/8", 1024)
    own = known[start]
    if form in ("recorded", "chosen"):
        return own
    if own["looked"] is None or own["looked"] > item["born"]:
        raise ValueError("MISMATCH an item before its handle's look")
    trained = sum(data.count(2*item["host"] + obs, item["born"]+1) for obs in (0, 1))
    return dict(selected=own["selected"], looked=item["born"], watched=0, trained=trained)


def numbers(raw, wide):
    """A stream as numbers. Bytes are numbers already."""
    if wide == 1:
        return raw
    out = look["Pulls"]("H", raw)
    if sys.byteorder != "little":
        out.byteswap()
    out.index()
    return out


def one(job):
    """Everything about one stream."""
    n, seed = job
    folder = root / f"{n}-{seed}"
    receipt = whole(folder / "stream.json", [generator, "--generate", str(n), "4", str(seed), str(full[n])])
    raw, wide = subprocess.check_output(receipt["command"]), 2 if n == 256 else 1
    recorded = json.loads(Path(f"runs/e2-centre/{n}-{seed}/stream.json").read_text())
    if {hashlib.sha256(raw).hexdigest()} != {receipt["sha256"], receipt["result"]["sha256"], recorded["sha256"]}:
        raise ValueError(f"MISMATCH stream of {n}-{seed}")
    rows, programs, looks, runs = {}, {receipt["program"]}, 0, {}
    names = {"stream.json"}
    for end in ends[n]:
        data = None
        for source in sources:
            for form in forms:
                path = folder / f"{source}-{form}{'-long' if end == 67108864 else ''}.json"
                if not path.exists():
                    continue
                names.add(path.name)
                if data is None:
                    data, seen = numbers(raw[:wide*(end + 1)], wide), {}
                own = whole(path, [generator, str(n), "4", str(seed), str(end), *words(n, source, form)])
                part, r = raw[:wide*(end + 1)], own["result"]
                if (own["sha256"], r["stream_digest"], r["head_updates"], r["failed"]) != (hashlib.sha256(part).hexdigest(), hashlib.md5(part).hexdigest(), end, None):
                    raise ValueError(f"MISMATCH run {path}")
                programs.add(own["program"])
                rows[n, seed, source, form, end] = figures(n, r, end)
                runs[source, form, end] = r
                for v in r["items"]:
                    known = watched(data, n, v, form, seen)
                    if {k: v.get(k) for k in known} != known:
                        raise ValueError(f"MISMATCH look of {v['host']} in {path}")
                    looks += 1
    if {p.name for p in folder.iterdir()} != names:
        raise ValueError(f"MISMATCH files of {n}-{seed}")
    for (source, form, end), r in runs.items():
        short = runs.get((source, form, 33554432))
        if end == 67108864 and [b for b in r["blocks"] if b[0] + block <= 33554432] != short["blocks"]:
            raise ValueError(f"MISMATCH the shorter run of {source} {form} on {seed}")
    return rows, programs, looks, {(n, seed): hashlib.sha256(raw[:wide*(repeated(n) + 1)]).hexdigest()}


def repeated(n):
    """How many pulls a replay has."""
    return 4194304 if n == 256 else full[n]


replayed = [(n, seed) for n, own in ((16, seeds), (64, seeds), (256, seeds[:1])) for seed in own]


def completed(digests):
    """The digests of the pulls that every replay reads. A stream on which no form ran yet has no
    folder, so it is made here."""
    out = {key: digests[key] for key in replayed if key in digests}
    for n, seed in replayed:
        if (n, seed) not in out:
            out[n, seed] = hashlib.sha256(subprocess.check_output([generator, "--generate", str(n), "4", str(seed), str(repeated(n))])).hexdigest()
    return out


def beside(by):
    """The recorded run of every seed, for each size, source and length at which some form ran."""
    out = {}
    for n, source, end in {(k[0], k[2], k[4]) for k in by}:
        for seed in seeds:
            old = json.loads(Path(f"runs/e2-centre/{n}-{seed}/{source}-centred.json").read_text())["result"]
            out[n, seed, source, "recorded", end] = figures(n, old, end)
    return out


def geometric(new, old, k):
    out = 1.
    for a, b in zip(new, old, strict=True):
        if a[k] is None or b[k] is None:
            return None
        out *= a[k]/b[k]
    return out**(1/len(new))


def middle(times):
    """The middle one of three, with a miss last."""
    return sorted(times, key=lambda t: (t is None, t))[1]


def judge(n, new, old):
    """The rule from its words, for three streams."""
    out, fails = {}, []
    for k in ("not_ready", "coin_items", "wrongly_removed"):
        out[k] = sum(r[k] for r in new)
        fails += [k] if out[k] else []
    out["copies_made"] = [sum(r["copies_made"] for r in rows) for rows in (new, old)]
    fails += ["copies_made"] if out["copies_made"][0] > out["copies_made"][1] else []
    out["ready"] = geometric(new, old, "all_ready_at")
    fails += [] if out["ready"] is not None and {16: out["ready"] <= 1, 64: out["ready"] <= .9, 256: out["ready"] < 1}[n] else ["ready"]
    for grid in ("T", "fine"):
        (a, b), (x, y) = ([sum(r[grid] is not None for r in rows) for rows in (new, old)], [middle([r[grid] for r in rows]) for rows in (new, old)])
        out[grid] = dict(arrive=[a, b], median=[x, y])
        fails += [grid] if a < b or (y is not None and (x is None or x > y)) else []
    for k in ("check_D",) if n == 256 else ("D", "second_half"):
        out[k] = geometric(new, old, k)
        fails += [k] if out[k] > 1.1 else []
    return dict(yes=not fails, fails=fails, **out)


def verdict(by):
    def arm(n, source, form):
        new, old = ([by.get((n, seed, source, f, ends[n][0])) for seed in seeds] for f in (form, "recorded"))
        return None if None in new else judge(n, new, old)
    out = dict(small={source: {} for source in sources}, large={})
    for source in sources:
        for form in forms:
            own = {str(n): arm(n, source, form) for n in (16, 64)}
            if None not in own.values():
                out["small"][source][form] = dict(yes=own["16"]["yes"] and own["64"]["yes"], **own)
            large = arm(256, source, form)
            if large:
                rows = {seed: by[256, seed, source, form, ends[256][0]] for seed in seeds}
                out["large"].setdefault(source, {})[form] = dict(large, open=[s for s, r in rows.items() if r["not_ready"] or None in (r["T"], r["fine"])])
    return out


def close(a, b):
    """Two verdicts, up to the last digits of a mean."""
    if isinstance(a, dict):
        return isinstance(b, dict) and a.keys() == b.keys() and all(close(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return isinstance(b, list) and len(a) == len(b) and all(map(close, a, b))
    return abs(a - b) <= 1e-9*abs(a) if type(a) is float else a == b


def table(name, keys):
    with open(root / f"{name}.csv", newline="") as f:
        rows = list(csv.DictReader(f))
    out = {tuple(r.pop(k) for k in keys): r for r in rows}
    if len(out) != len(rows):
        raise ValueError(f"MISMATCH {name} has a row twice")
    return out


def matched(name, keys, expected):
    rows = table(name, keys)
    if set(rows) != {tuple(map(str, key)) for key in expected}:
        raise ValueError(f"MISMATCH rows of {name}")
    for key, own in expected.items():
        compare(rows[tuple(map(str, key))], own, f"{name} {key}")


def summed(by):
    out = {}
    for arm in {(k[0], *k[2:]) for k in by}:
        own = [r for k, r in by.items() if (k[0], *k[2:]) == arm]
        for figure in own[0]:
            there = [r[figure] for r in own if r[figure] is not None]
            if there:
                out[(*arm, figure)] = dict(streams=len(there), sum=sum(there), mean=mean(there), least=min(there), median=median(there), most=max(there))
    return out


def replays(program, digests):
    """Hold the receipts against the records and the streams made again."""
    want = {(n, seed, source): repeated(n) for n, seed in replayed for source in sources}
    if {p.name for p in (root / "replay").iterdir()} != {f"{n}-{seed}-{source}.json" for n, seed, source in want}:
        raise ValueError("MISMATCH replays")
    for (n, seed, source), steps in want.items():
        there = Path(f"runs/e2-centre/{n}-{seed}/{source}-centred.json")
        own = whole(root / "replay" / f"{n}-{seed}-{source}.json", [generator, str(n), "4", str(seed), str(steps), *centre["words"](n, source, "centred")])
        old = json.loads(there.read_text())["result"]
        r = own["result"]
        if (r["repeats"], r["pulls"], r["plain"], own["program"]) != (str(there), steps, digest({k: v for k, v in old.items() if k not in volatile}), program):
            raise ValueError(f"MISMATCH receipt of {there}")
        if own["sha256"] != digests[n, seed]:
            raise ValueError(f"MISMATCH stream of the receipt of {there}")
    return len(want)


def main():
    folders = sorted({tuple(map(int, p.name.split("-"))) for p in root.glob("[0-9]*-*")}, reverse=True)
    by, programs, looks, digests = {}, set(), 0, {}
    with ProcessPoolExecutor(max_workers=4) as pool:
        for rows, made_by, count, known in pool.map(one, folders):
            by.update(rows)
            programs |= made_by
            looks += count
            digests.update(known)
    by.update(beside(by))
    if len(programs) != 1:
        raise ValueError("MISMATCH programs")
    matched("seeds", ("drawers", "seed", "source", "form", "pulls"), by)
    matched("table", ("drawers", "source", "form", "pulls", "figure"), summed(by))
    if not close(json.loads((root / "verdict.json").read_text()), json.loads(json.dumps(verdict(by)))):
        raise ValueError("MISMATCH verdict")
    print(f"{len(folders)} streams, {len(by)} rows, {looks} looks, {replays(*programs, completed(digests))} replays, the tables and the verdict agree", flush=True)


if __name__ == "__main__":
    main()
