"""Check the records in runs/e2-clock without the study's code. From the saved events, blocks
and errors, and from the streams, compute again how far the two clocks agree, each arrival,
the causes found, copies, admission steps, matches and the verdict, straight from
settings.json. Compare them with the tables and with what was saved. Rebuild every look with
runs/e2-found/check.py. No learner runs.

Reads the fixed records of one phase and writes nothing. The only argument is the phase.
Runs only the generator built in this checkout.
"""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import csv
import hashlib
import json
from math import exp, inf, log
from pathlib import Path
import runpy
from statistics import mean, median
import subprocess

root = Path("runs/e2-clock")
found = runpy.run_path("runs/e2-found/check.py")
rebuild, generator = found["check"], found["generator"]
heads = runpy.run_path("runs/e2-heads/check.py")
arrives, doubling, pins, agrees = (heads[k] for k in ("arrives", "doubling", "pins", "agrees"))
arms = ("keep", "restart", "supplied")


def looks(folder):
    return rebuild(folder)


def one_setting(keep, restart):
    """The commands of the two clocks differ in one setting, there once and only for restart."""
    if restart.count("fits=restart") != 1 or [w for w in restart if w != "fits=restart"] != keep:
        raise ValueError("MISMATCH commands")


def pulls(n, seed, saved):
    """The stream, from the command it must have had, never from the saved one."""
    command = [generator, "--generate", str(n), "4", str(seed), str(65536*n)]
    if saved["command"] != command:
        raise ValueError("MISMATCH stream command")
    data = subprocess.check_output(command)
    if hashlib.sha256(data).hexdigest() != saved["sha256"]:
        raise ValueError("MISMATCH stream")
    return data


def cause(n, host):
    """A cause's number, or None for a coin. Half the drawers share conventions in groups of
    four, a quarter stick and the rest are coins."""
    drawer = host // 2
    return drawer // 4 if drawer < n//2 else n//8 + drawer - n//2 if drawer < 3*n//4 else None


def agree(keep, restart):
    """The clocks agree on the first admission with its shares, and on every block that ends
    before they first admit different items. Return that step, None if there is none."""
    a, b = (r["growth"]["events"] for r in (keep, restart))
    start = min((e[0] for e in a + b), default=None)
    if [e for e in a if e[0] == start] != [e for e in b if e[0] == start]:
        raise ValueError("MISMATCH first admission")
    apart = {tuple(e[:3]) for e in a} ^ {tuple(e[:3]) for e in b}
    at = min((e[0] for e in apart), default=inf)
    ones, others = ([v for v in [*r["blocks"], *r["after"], r["final"]] if v[0] + 10000 <= at] for r in (keep, restart))
    if ones != others or (at == inf and (keep["items"], keep["selection"]) != (restart["items"], restart["selection"])):
        raise ValueError("MISMATCH early change")
    return None if at == inf else at


def matches(data, r):
    """Every handle's labels until its item came, or to the end."""
    born = {host: at for at, host, *_ in r["growth"]["events"]}
    return sum(born.get(pair // 2, inf) >= t for t, pair in enumerate(data) if t)


def read(n, r, pin):
    if r["failed"] is not None:
        return None
    times = arrives(doubling(r["blocks"]), pin), arrives(r["blocks"], pin)
    if times != (r["T"], r["fine"]):
        raise ValueError("MISMATCH arrival")
    own = {}
    for v in r["items"]:
        own.setdefault(cause(n, v["host"]), []).append(v)
    coins = len(own.pop(None, []))
    known = len(own) == n//8 + n//4
    looked = [min((v["looked"] for v in vs if v["looked"] is not None), default=inf) for vs in own.values()]
    return dict(D=r["final"][1], arrival=times[0], fine=times[1], coin_items=coins, missing=n//8 + n//4 - len(own),
                copies=sum(len(vs) - 1 for vs in own.values()), steps=len({v["born"] for v in r["items"]} - {0}),
                all_found=max(min(v["born"] for v in vs) for vs in own.values()) if known else None,
                all_looked=max(looked) if known and max(looked) < inf else None)


def judge(data, pin, margin):
    """The lines of the decision, in its order, on lists of streams by size and arm."""
    runs = [data[n, arm] for n in (16, 64) for arm in arms]
    if any(None in data[n, arm] for n in (16, 64) for arm in ("keep", "supplied")):
        raise ValueError("MISMATCH failed baseline")
    if any(None in r for r in runs):
        return dict(winner="keep", checks=dict(runs=False))
    total = lambda n, arm, k: sum(r[k] for r in data[n, arm])
    count = lambda n, arm, k: sum(r[k] is not None for r in data[n, arm])
    middle = lambda n, arm: median([r["arrival"] for r in data[n, arm] if r["arrival"] is not None] or [inf])
    met = lambda n, arm: (mean(r["D"] for r in data[n, arm]) < pin[n] and 2*count(n, arm, "arrival") > len(data[n, arm])
                          and 2*sum(r["D"] < pin[n] for r in data[n, arm]) > len(data[n, arm]))
    sizes, error, gains, lower = (16, 64), {}, dict(arrival={}, copies={}), dict(arrival=0, copies=0)
    for n in sizes:
        error[n] = total(n, "restart", "D") / total(n, "keep", "D")
        logs = [[log(r["fine"] or 65536*n) for r in data[n, arm]] for arm in ("keep", "restart")]
        gains["arrival"][n] = exp(mean(logs[1]) - mean(logs[0]))
        gains["copies"][n] = (total(n, "restart", "copies") or 1) / (total(n, "keep", "copies") or 1)
        for k, (old, new) in dict(arrival=logs, copies=[[r["copies"] for r in data[n, arm]] for arm in ("keep", "restart")]).items():
            lower[k] += sum((b < a) - (b > a) for a, b in zip(old, new, strict=True))
    middle_of = {k: (v[16]*v[64])**.5 for k, v in dict(error=error, **gains).items()}
    clear = {k: middle_of[k] <= 1 - margin and lower[k] > 0 and max(gains[k].values()) <= 1 + margin and middle_of[other] <= 1 + margin
             for k, other in (("arrival", "copies"), ("copies", "arrival"))}
    checks = dict(
        runs=True, conditions=all(met(n, arm) for n in sizes for arm in ("restart", "supplied")),
        causes=all(total(n, "restart", "missing") <= total(n, "keep", "missing") for n in sizes),
        coins=all(total(n, "restart", "coin_items") <= total(n, "keep", "coin_items") for n in sizes),
        arrivals=all(count(n, "restart", k) >= count(n, "keep", k) for n in sizes for k in ("arrival", "fine")),
        no_later=all(middle(n, "restart") < inf and middle(n, "restart") <= min(middle(n, "keep"), 2*middle(n, "supplied"))
                     and middle(n, "supplied") < inf for n in sizes),
        error=middle_of["error"] <= 1 and max(error.values()) <= 1 + margin, gain=any(clear.values()))
    return dict(winner="restart" if all(checks.values()) else "keep", checks=checks, clear=clear, error=error, gains=gains,
                overall=middle_of)


def compare(row, own):
    """A row of seeds.csv against the same figures from the record."""
    for k, v in own.items():
        if row[k] != ("" if v is None else str(v)):
            raise ValueError(f"MISMATCH {k} of {row['arm']} on {row['drawers']}-{row['seed']}")


def main(phase):
    settings = json.loads((root / "settings.json").read_text())
    pin, prefix = pins(Path("reference/expected.txt").read_text()), "choose-" if phase == "choose" else ""
    seeds = {n: settings["choose"] if phase == "choose" else settings["report"][str(n)] for n in (16, 64)}
    with open(root / f"{prefix}seeds.csv", newline="") as f:
        saved = {(int(r["drawers"]), int(r["seed"]), r["arm"]): r for r in csv.DictReader(f)}
    data, programs, folders = {(n, arm): [] for n in seeds for arm in arms}, Counter(), []
    for n in seeds:
        for seed in seeds[n]:
            folder = root / phase / f"{n}-{seed}"
            folders.append(folder)
            records = {arm: json.loads((folder / f"{arm}.json").read_text()) for arm in arms}
            one_setting(records["keep"]["command"], records["restart"]["command"])
            programs.update(r["program"] for r in records.values())
            runs = {arm: r["result"] for arm, r in records.items()}
            stream = pulls(n, seed, json.loads((folder / "stream.json").read_text())["result"])
            at = agree(runs["keep"], runs["restart"]) if all(runs[a]["failed"] is None for a in arms[:2]) else None
            for arm, r in runs.items():
                own = read(n, r, pin[n])
                data[n, arm].append(own)
                if own:
                    fits = dict(matches=matches(stream, r), split=at) if arm != "supplied" else {}
                    compare(saved[n, seed, arm], {**own, **fits})
    again = judge(data, pin, settings["margin"])
    if not agrees(again, json.loads((root / f"{prefix}verdict.json").read_text())):
        raise ValueError("MISMATCH verdict")
    print("clocks, arrivals, items, matches and verdict agree", again["winner"], flush=True)
    print("programs", dict(programs), flush=True)
    with ProcessPoolExecutor(max_workers=2) as pool:
        for name, count in pool.map(looks, folders):
            if not count:
                raise ValueError(f"MISMATCH {name} has no items")
            print(name, count, "items agree", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=["choose", "report"], default="report")
    main(parser.parse_args().phase)
