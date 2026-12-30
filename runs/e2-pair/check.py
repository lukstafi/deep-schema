"""Check the records, tables and verdict of runs/e2-pair without its study.py and tables.py.

Make every stream again and compare its digest. A run without centred heads left a receipt, which
must name the record in runs/e2-change/trial. A run with them must have made,
watched and removed the same items as the one with today's step in those records, whose own check
replays the life of every item. Its folds must be those of its stale items, step by step. On the
part before the change every arm of a source with the same step must agree while nothing has gone.
Compute every arrival, mean error, median and ratio again from the saved blocks, then the verdict.

Boundary: nothing here learns. What the heads of the pair did is checked by the tests of
lib/workshop_heads.ml and lib/growth.ml, and by the fact that they read the same items. The means and
the folds are held against the tables only. Reads fixed records and writes nothing. Runs only the
generator built in this checkout, for up to three streams at once.
"""
from concurrent.futures import ThreadPoolExecutor
import csv
from fractions import Fraction
import hashlib
import json
from math import exp, inf, isclose, log
from pathlib import Path
import subprocess

root, trial = Path("runs/e2-pair"), Path("runs/e2-change/trial")
settings = json.loads((root / "settings.json").read_text())
words = json.loads(Path("runs/e2-change/settings.json").read_text())["commands"]
exe, sizes, usual, block = "_build/default/bin/e2.exe", (16, 64), 65536, 10000
MACHINE = ("processor_seconds", "steps_per_second", "peak_heap_bytes")


def need(ok, what):
    if not ok:
        raise ValueError(f"MISMATCH {what}")



def pins():
    lines = [line.split("#")[0].partition("=") for line in Path("reference/expected.txt").read_text().splitlines()]
    return {n: next(Fraction(v.strip()) for k, _, v in lines if k.strip() == f"workshop.threshold.{n}.pinned") for n in sizes}


def arrival(blocks, pin, fine):
    """The first check from which the error stays below the pin."""
    own = [b for b in blocks if fine or b[0] in {1000*2**k for k in range(20)}]
    late = [i for i, b in enumerate(own) if not b[1] < pin]
    first = late[-1] + 1 if late else 0
    return own[first][0] if first < len(own) else None


def items_of(r):
    growth = r["growth"]
    return [r.get("items"), growth, r.get("removals"), r.get("silenced_by_host"), [[b[0], b[7]] for b in [*r["blocks"], r["final"]]]]


def middle(times):
    out = sorted(inf if t is None else t for t in times)[1]
    return None if out == inf else out


def geometric(a, b, k):
    return exp(sum(log(x[k]/y[k]) for x, y in zip(a, b, strict=True))/len(a))


def compare(a, b):
    out = {k: geometric(a, b, k) for k in ("D", "second_half")}
    fine = {g: [middle([x[g] for x in own]) for own in (a, b)] for g in ("T", "fine")}
    slow = any((p or inf) > (q or inf) for p, q in fine.values())
    return dict(out, **fine, yes=max(out.values()) <= settings["rule"]["ratio"] and not slow)


def same(found, expected, where):
    if isinstance(expected, dict):
        need(found.keys() == expected.keys(), f"keys of {where}")
        for k in expected:
            same(found[k], expected[k], f"{where} {k}")
    elif isinstance(expected, list):
        need(len(found) == len(expected), where)
        for i, (a, b) in enumerate(zip(found, expected)):
            same(a, b, f"{where} {i}")
    elif isinstance(expected, float) and not isinstance(found, bool) and found is not None:
        need(isclose(found, expected, rel_tol=1e-9), where)
    else:
        need(found == expected and isinstance(found, bool) == isinstance(expected, bool), where)


def streams(key):
    n, seed, world = key
    length = [str(n*settings["steady"])] if world == "steady" else [str(n*usual), str(2*n*usual)]
    data = subprocess.check_output([exe, "--generate" if world == "steady" else "--generate-change", str(n), "4", str(seed), *length])
    return hashlib.sha256(data).hexdigest(), hashlib.md5(data).hexdigest()


def read(n, seed, source, arm, world, digests):
    """A run's own result, held against its command, its stream and its items under today's step."""
    own, where = settings["arms"][arm], f"{n} {seed} {source} {arm} {world}"
    centred = "step=centred" in own["words"]
    name = f"{source}-{arm}{'-steady' if world == 'steady' else '' if centred else '-repeats'}.json"
    record = json.loads((root / f"{n}-{seed}" / name).read_text())
    length, how = (n*settings["steady"], []) if world == "steady" else (2*n*usual, [f"change={n*usual}:{own['start']}"])
    command = [exe, str(n), "4", str(seed), str(length), *words[str(n)][source].split(), *own["words"].split(), *how]
    need(record["command"] == command and record["sha256"] == digests[0], f"command or stream of {where}")
    if world == "steady":
        r = record["result"]
    else:
        plain = {"weeded-centred": "weeded", "kept-centred": "kept", "fresh-centred": "fresh", "steps-centred": "steps"}
        base = plain.get(arm.removesuffix("-means"), arm)
        old = json.loads((trial / f"{n}-{seed}" / f"{source}-{base}.json").read_text())["result"]
        if centred:
            r = record["result"]
            need(items_of(old) == items_of(r) and (old["before"] is None or items_of(old["before"]) == items_of(r["before"])), f"items of {where}")
        else:
            r = old
            need(record["result"]["repeats"] == str(trial / f"{n}-{seed}" / f"{source}-{arm}.json"), f"receipt of {where}")
    need((r["failed"], r["stream_digest"]) == (None, digests[1]), f"end or stream of {where}")
    if "folds" in r:
        need([f[:2] for f in r["folds"]] == [[at, host] for at, host, _, by in r["removals"] if by is None], f"folds of {where}")
    return record["program"], r


def figures(r, pin):
    out = dict(T=arrival(r["blocks"], pin, False), fine=arrival(r["blocks"], pin, True), D=r["final"][1], second_half=r["selection"])
    need((out["T"], out["fine"]) == (r["T"], r["fine"]), "arrivals")
    return out


def main():
    seeds, pin, sources = settings["seeds"], pins(), settings["sources"]
    keys = [(n, seed, world) for n in sizes for seed in seeds for world in ("changed", "steady")]
    with ThreadPoolExecutor(3) as pool:
        digests = dict(zip(keys, pool.map(streams, keys)))
    runs, programs, raw = {}, set(), {}
    for n, seed, world in keys:
        for source in sources:
            for arm in sources[source] if world == "changed" else settings["steady_arms"] if source != "oracle" else ():
                program, r = read(n, seed, source, arm, world, digests[n, seed, world])
                programs.add(program)
                raw[n, seed, source, arm, world] = r
                runs[n, seed, source, arm, world] = figures(r, pin[n])
                if world == "changed" and r["before"] is not None and settings["arms"][arm]["start"] != "means":
                    runs[n, seed, source, arm, "ordinary"] = figures(r["before"], pin[n])
    need(len(programs) == 1, "programs")
    for (n, seed, source, arm, world), r in raw.items():
        if arm == "weeded-centred" and world == "changed" and not any(by is None for *_, by in r["before"]["removals"]):
            alone = raw[n, seed, source, "kept-centred", "changed"]["before"]
            need(all(r["before"][k] == v for k, v in alone.items() if k not in MACHINE and k not in ("removals", "silenced_by_host", "source_auxiliary")),
                 f"a pair without a stale item is centred heads alone, {n} {seed} {source}")
    with (root / "seeds.csv").open() as f:
        rows = list(csv.DictReader(f))
    need(len(rows) == len(runs), "rows of seeds.csv")
    for row in rows:
        own = runs[int(row["drawers"]), int(row["seed"]), row["source"], row["arm"], row["world"]]
        for k, v in own.items():
            need(row[k] == ("" if v is None else str(v)), f"{k} of {row['source']} {row['arm']} in seeds.csv")

    def of(n, source, arm, world="changed"):
        return [runs[n, seed, source, arm, world] for seed in seeds]

    with (root / "table.csv").open() as f:
        for row in csv.DictReader(f):
            own = of(int(row["drawers"]), row["source"], row["arm"], row["world"])
            for g in ("T", "fine"):
                m = middle([r[g] for r in own])
                need(int(row[f"{g}_arrivals"]) == sum(r[g] is not None for r in own) and (float(row[f"{g}_median"]) if row[f"{g}_median"] else None) == m, "medians")
            need(all(isclose(float(row[k]), sum(r[k] for r in own)/3, rel_tol=1e-9) for k in ("D", "second_half")), "mean errors")
    out = {}
    for n in sizes:
        for source in sources:
            own = out[f"{n} {source}"] = {}
            pair = "kept-centred" if source == "oracle" else "weeded-centred"
            p = of(n, source, pair)
            if source != "oracle":
                own["recovers"] = sum(r["fine"] is not None for r in p)
                for world, others in (("changed", ("weeded", "kept-centred")), ("ordinary", ("weeded", "kept-centred")), ("steady", ("kept-centred",))):
                    own[world] = {arm: compare(of(n, source, pair, world), of(n, source, arm, world)) for arm in others}
                start = of(n, source, "fresh-centred")
                a, b = middle([r["fine"] for r in p]), middle([r["fine"] for r in start])
                own["fresh"] = dict(D=geometric(p, start, "D"), second_half=geometric(p, start, "second_half"), fine=[a, b],
                                    yes=(a or inf) <= (inf if b is None else b*2**0.25 + 1))
                own["together"] = own["recovers"] == 3 and own["fresh"]["yes"] and all(
                    v["yes"] for w in ("changed", "ordinary", "steady") for v in own[w].values())
            new = of(n, source, f"{pair}-means")
            share = {k: geometric(new, p, k) for k in ("D", "second_half")}
            earlier = sum((x["fine"] or inf) < (y["fine"] or inf) for x, y in zip(new, p))
            own["old_means"] = dict(share, earlier=earlier, hold_back=earlier >= 2 or min(share.values()) < 0.9)
    same(json.loads((root / "verdict.json").read_text()), out, "verdict")
    print(f"{len(raw)} runs on {len(keys)} streams, {len(rows)} rows and the verdict: ok")


if __name__ == "__main__":
    main()
