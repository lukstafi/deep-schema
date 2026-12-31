"""Make seeds.csv, shares.csv, limits.csv and verdict.json in runs/e2-wait from its records. Runs no learner.

seeds.csv has a row for each run. A drawer's first item is that of the handle that got one first,
and its wait is the number of labels that this handle had then, the first pull of the stream left
out. shares.csv follows the handles that still wait: those of sticking drawers without an item, at
every 1,024th label, over all seeds. limits.csv is a calculation: the largest share that a line in
the age can explain of a sticking handle's error, with a constant and without. verdict.json is what the rule of settings.json says.

Reads the records and settings under the rules of study.py and makes the parts of the streams that
the arms read again, to count labels. Writes these four fixed paths, as study.py writes its own.
"""
from bisect import bisect_right
from concurrent.futures import ProcessPoolExecutor
import csv
import hashlib
import importlib.util
import json
from math import inf, prod
from statistics import mean, median
import struct

spec = importlib.util.spec_from_file_location("wait", "runs/e2-wait/study.py")
study = importlib.util.module_from_spec(spec)
spec.loader.exec_module(study)
fresh, settings, arms = study.fresh, study.settings, study.arms
every = 1024


def result(n, seed, arm):
    path = study.root / f"{n}-{seed}" / f"{arm}.json"
    record = fresh.load(path)
    if record is None or not fresh.matches(record, record["program"], study.command(n, seed, arm), record["sha256"]):
        raise ValueError(f"MISMATCH record {path}")
    return record["result"]


def pulled(n, seed):
    """The steps at which each handle was pulled, the first pull of the stream left out."""
    longest = max(study.pulls(n, arm) for arm in arms)
    data = study.stream(n, seed, longest)
    if hashlib.sha256(data).hexdigest() != fresh.load(study.root / f"{n}-{seed}" / "stream.json")["result"]["parts"][str(longest)]:
        raise ValueError(f"MISMATCH stream of {n}-{seed}")
    pairs = struct.unpack(f"<{longest + 1}H", data) if n == study.big else data
    out = [[] for _ in range(2*n)]
    for step, pair in enumerate(pairs):
        out[pair >> 1].append(step)
    if out[pairs[0] >> 1][0] == 0:
        del out[pairs[0] >> 1][0]
    return out


def firsts(n, events):
    """The first item of each cause by kind, and the items for coins and beyond the first."""
    owner, kinds = fresh.found.owners(n), [kind for kind, _ in fresh.found.layout["layout"](n, 4)]
    first, coins, copies = dict(convention={}, sticking={}), 0, 0
    for at, host, *_ in events:
        cause = owner[host]
        kind = kinds[cause]
        if kind == "coin":
            coins += 1
        elif cause in first[kind]:
            copies += 1
        else:
            first[kind][cause] = at, host
    return first, coins, copies


def middle(own, drawers):
    """The median over so many drawers. One without an item is later than any other."""
    value = median([*own, *[inf]*(drawers - len(own))])
    return None if value == inf else value


def rows(key):
    n, seed = key
    steps, out = pulled(n, seed), []
    for arm in arms:
        r = result(n, seed, arm)
        first, coins, copies = firsts(n, r["growth"]["events"])
        items = sorted(first["sticking"].values())
        waits = sorted(bisect_right(steps[host], at) for at, host in items)
        whole = len(items) == n//4
        out.append(dict(
            drawers=n, seed=seed, arm=arm, pulls=study.pulls(n, arm), conventions=len(first["convention"]), sticking=len(items),
            sticking_drawers=n//4, coin_items=coins, copies=copies, convention_last=max(at for at, _ in first["convention"].values()),
            sticking_first=items[0][0] if items else None, sticking_median=middle([at for at, _ in items], n//4),
            sticking_last=items[-1][0] if whole else None, wait_median=middle(waits, n//4),
            wait_last=waits[-1] if whole else None, test_initial=r["test_initial"], processor_seconds=r["processor_seconds"]))
    return out


def followed(n, arm):
    """One row for each count of labels at which a handle still waits."""
    at = {}
    for seed in settings["seeds"]:
        for _, _, labels, total, left, age, offset in result(n, seed, arm)["followed"]:
            if labels % every == 0:
                at.setdefault(labels, []).append((1 - left/total, age, offset, total/512, left/512))
    for labels, own in sorted(at.items()):
        shares = [v[0] for v in own]
        yield dict(drawers=n, arm=arm, labels=labels, handles=len(own), share_mean=mean(shares), share_median=median(shares),
                   passing=sum(s >= 0.1 for s in shares), age_mean=mean(v[1] for v in own), offset_mean=mean(v[2] for v in own),
                   before_mean=mean(v[3] for v in own), after_mean=mean(v[4] for v in own))


def limit(n):
    """The best line for what is left of a sticking handle's outcome when its mean is known. The
    handle is pulled with probability 1/(2N) and so is the other handle of its drawer. A pull empties
    the drawer, which refills with probability 1/N after each step. The last outcome says nothing,
    since the drawer is empty after either, but without a constant it can stand in for part of one."""
    own, other, refill = 1/(2*n), 1/(2*n - 1), 1/n
    chance, opens = own, refill
    mass = age = square = both = 0.
    for gap in range(1, 200*n):
        a = min(1., gap/n)
        mass, age, square, both = mass + chance*opens, age + chance*a, square + chance*a*a, both + chance*a*opens
        chance, opens = chance*(1 - own), refill + (1 - refill)*(1 - other)*opens
    shared, spread, variance = both - age*mass, square - age*age, mass*(1 - mass)
    # The last outcome is 1 as often as this one, apart from the age.
    without = shared**2/(square - (age*mass)**2/mass)/variance
    return dict(drawers=n, opens=mass, slope=shared/spread, offset=-age*shared/spread, with_constant=shared**2/spread/variance,
                without_constant=without)


def verdict(own):
    rule, sizes = settings["rule"], study.sizes

    def last(n, arm):
        return [inf if r["sticking_last"] is None else r["sticking_last"] for r in own if (r["drawers"], r["arm"]) == (n, arm)]

    def ratio(n, arm):
        return prod(a/b for a, b in zip(last(n, arm), last(n, "waiting"), strict=True))**(1/len(settings["seeds"]))

    def wait(n):
        return median(inf if r["wait_median"] is None else r["wait_median"] for r in own if (r["drawers"], r["arm"]) == (n, "constant"))

    ratios = {arm: {str(n): ratio(n, arm) for n in sizes} for arm in arms if arm != "waiting"}
    growth = wait(study.big)/wait(64)
    tests = dict(constant=all(ratios["constant"][k] <= most for k, most in rule["constant"].items()), growth=growth <= rule["growth"],
                 sign=all(v >= rule["sign"] for v in ratios["sign"].values()),
                 own=all(a >= b for n in sizes for a, b in zip(last(n, "own"), last(n, "waiting"), strict=True)))
    finite = {arm: {k: None if v == inf else v for k, v in r.items()} for arm, r in ratios.items()}
    return dict(ratios=finite, growth=growth, tests=tests, named=all(tests.values()))


def write(name, own):
    with fresh.e2["output"](study.root / f"{name}.csv") as f:
        out = csv.DictWriter(f, list(own[0]), lineterminator="\n")
        out.writeheader()
        out.writerows(own)


def main():
    keys = [(n, seed) for n in study.sizes for seed in settings["seeds"]]
    with ProcessPoolExecutor(max_workers=3) as pool:
        own = [row for some in pool.map(rows, keys) for row in some]
    write("seeds", own)
    write("shares", [row for n in study.sizes for arm in arms for row in followed(n, arm)])
    write("limits", [limit(n) for n in study.sizes])
    said = verdict(own)
    fresh.save(study.root / "verdict.json", said)
    print(json.dumps(said, indent=1))


if __name__ == "__main__":
    main()
