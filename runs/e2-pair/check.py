"""Check the records, tables and verdict of runs/e2-pair without its study.py and tables.py.

Make every stream again and compare its digest. A run without centred heads left a receipt, which
must name the record in runs/e2-change/trial. A run with them must have made,
watched and removed the same items as the one with today's step in those records, whose own check
replays the life of every item. Its folds must be those of the items that went by their own look, step by step. Such an item is stale
only if it was there at the change, which then moved its drawer or its group. On the
part before the change every arm of a source with the same step must agree while nothing has gone.
Compute every column of both tables again from the saved records, then the verdict. Each table must
have one row for each run and world, or each arm, and no other. settings.json must have been the same
at every record's commit as it is now.

Boundary: nothing here learns. What the heads of the pair did is checked by the tests of
lib/workshop_heads.ml and lib/growth.ml, and by the fact that they read the same items. Their errors,
means and folds are what the runs printed. Reads fixed records and writes nothing. Runs only the
generator built in this checkout, for up to three streams at once.
"""
from collections import defaultdict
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
            r = dict(old, processor_seconds=record["result"]["processor_seconds"])
            need(record["result"]["repeats"] == str(trial / f"{n}-{seed}" / f"{source}-{arm}.json"), f"receipt of {where}")
    need((r["failed"], r["stream_digest"]) == (None, digests[1]), f"end or stream of {where}")
    if "folds" in r:
        need([f[:2] for f in r["folds"]] == [[at, host] for at, host, _, by in r["removals"] if by is None], f"folds of {where}")
    return record["program"], record["commit"], r


def classes(n, places, errors):
    """The mean error of each kind over its causes: N/8 groups of four, N/4 sticking drawers and as many
    coins, in this order. A sticking drawer or a coin that kept its own place stayed."""
    out = {"convention": errors[:n//8]}
    for i in range(n//2):
        name = ("sticking" if i < n//4 else "coin") + ("_stayed" if places[n//2 + i] == n//2 + i else "_new")
        out.setdefault(name, []).append(errors[n//8 + i])
    return {k: sum(v)/len(v) for k, v in out.items()}


def far(means):
    return max(abs(m - 0.5) for m in means)


def furthest_moves(before, r):
    """An input's mean since the change, from its two means and the pulls each covers. First the
    inputs alive at the end, then the items that went by their own look."""
    def told(x):
        items = x["items"] if "items" in x else [dict(host=i, born=0) for i, _ in enumerate(x["means"])]
        return {(v["host"], v["born"]): (m*(x["head_updates"] - v["born"]), x["head_updates"] - v["born"]) for v, m in zip(items, x["means"], strict=True)}
    old, gone = told(before), {}
    looks = [(at, host, born) for at, host, born, by in r.get("removals", []) if by is None]
    for (at, host, born), (_, _, m, _) in zip(looks, r.get("folds", []), strict="folds" in r):
        gone[host, born] = (m*(at - born), at - born)
    for later in (told(r), gone):
        out = []
        for key, (total, count) in later.items():
            if key in old:
                was, pulls = old[key]
                out.append(abs((total - was)/(count - pulls) - was/pulls))
        yield max(out, default=None)


def figures(n, r, pin, before, places, restarted):
    out = dict(T=arrival(r["blocks"], pin, False), fine=arrival(r["blocks"], pin, True), D=r["final"][1], second_half=r["selection"])
    need((out["T"], out["fine"]) == (r["T"], r["fine"]), "arrivals")
    out.update(classes(n, places, r["final"][6]))
    if r["growth"] is not None:
        out.update(items=r["growth"]["alive"] if "items" in r else None, made=len(r["growth"]["events"]))
    if "removals" in r:
        there = {(v["host"], v["born"]) for v in before["items"]} if before else set()
        own = [(host, born) in there and (places[host//2] < n//2 or places[host//2] != host//2)
               for _, host, born, by in r["removals"] if by is None]
        out.update(stale_removed=sum(own), unchanged_removed=len(own) - sum(own))
    if "means" in r and not restarted:
        out["mean_off"] = far(r["means"])
        if r.get("folds"):
            out.update(folds=len(r["folds"]), fold_off=far(f[2] for f in r["folds"]), fold_apart=max(f[3] for f in r["folds"]),
                       fold_bound=max(2*n*f[3]**2 for f in r["folds"])**0.5)
        if before:
            out["moved"], out["moved_gone"] = furthest_moves(before, r)
    return out


def hold(row, own, where):
    """Every column of a table's row against its own value. One that has none must be blank."""
    for k, text in row.items():
        v = own.get(k)
        if isinstance(v, (int, float)) and text:
            need(isclose(float(text), v, rel_tol=1e-9, abs_tol=1e-12), f"{k} of {where}")
        else:
            need(text == ("" if v is None else str(v)), f"{k} of {where}")
    need(all(k in row for k, v in own.items() if v is not None), f"columns of {where}")


def table_row(own):
    out = {}
    for g in ("T", "fine"):
        out[f"{g}_arrivals"], out[f"{g}_median"] = sum(r[g] is not None for r in own), middle([r[g] for r in own])
    for k in set().union(*own) - {"T", "fine"}:
        there = [r[k] for r in own if r.get(k) is not None]
        if there:
            out[k] = sum(there) if k == "folds" else max(there) if k in ("mean_off", "fold_off", "fold_apart", "fold_bound", "moved", "moved_gone") else sum(there)/len(there)
    return out


def main():
    seeds, pin, sources = settings["seeds"], pins(), settings["sources"]
    keys = [(n, seed, world) for n in sizes for seed in seeds for world in ("changed", "steady")]
    with ThreadPoolExecutor(3) as pool:
        digests = dict(zip(keys, pool.map(streams, keys)))
    runs, programs, commits, raw = {}, set(), set(), {}
    for n, seed, world in keys:
        for source in sources:
            for arm in sources[source] if world == "changed" else settings["steady_arms"] if source != "oracle" else ():
                program, commit, r = read(n, seed, source, arm, world, digests[n, seed, world])
                programs.add(program)
                commits.add(commit)
                raw[n, seed, source, arm, world] = r
                before, still, restarted = r.get("before"), list(range(n)), settings["arms"][arm]["start"] == "means"
                runs[n, seed, source, arm, world] = dict(
                    figures(n, r, pin[n], before, r.get("places", still), restarted), processor_seconds=r["processor_seconds"])
                if before is not None and not restarted:
                    runs[n, seed, source, arm, "ordinary"] = figures(n, before, pin[n], None, still, False)
    need(len(programs) == 1, "programs")
    for commit in commits:
        then = subprocess.run(["git", "show", f"{commit}:{root / 'settings.json'}"], capture_output=True).stdout
        need(then == (root / "settings.json").read_bytes(), f"settings at {commit}")
    for (n, seed, source, arm, world), r in raw.items():
        if arm == "weeded-centred" and world == "changed" and not any(by is None for *_, by in r["before"]["removals"]):
            alone = raw[n, seed, source, "kept-centred", "changed"]["before"]
            need(all(r["before"][k] == v for k, v in alone.items() if k not in MACHINE and k not in ("removals", "silenced_by_host", "source_auxiliary")),
                 f"a pair without a stale item is centred heads alone, {n} {seed} {source}")
    groups = defaultdict(list)
    for (n, seed, source, arm, world), own in sorted(runs.items()):
        groups[n, source, arm, world].append(own)
    for name, expected, by in (("seeds.csv", runs, ("drawers", "seed", "source", "arm", "world")),
                               ("table.csv", {k: table_row(own) for k, own in groups.items()}, ("drawers", "source", "arm", "world"))):
        with (root / name).open() as f:
            rows = {tuple(int(row.pop(k)) if k in ("drawers", "seed") else row.pop(k) for k in by): row for row in csv.DictReader(f)}
        with (root / name).open() as f:
            need(rows.keys() == expected.keys() and len(list(csv.DictReader(f))) == len(expected), f"rows of {name}")
        for key, row in rows.items():
            hold(row, expected[key], f"{key} in {name}")

    def of(n, source, arm, world="changed"):
        return [runs[n, seed, source, arm, world] for seed in seeds]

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
    print(f"{len(raw)} runs on {len(keys)} streams, {len(runs)} and {len(groups)} rows and the verdict: ok")


if __name__ == "__main__":
    main()
