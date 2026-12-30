"""Check the records in runs/e2-clock without the study's code. From the saved events, blocks
and errors, and from the streams, compute again how far the two clocks agree, each arrival,
the causes found, copies, admission steps, matches and the verdict, straight from
settings.json. Compare them with the tables and with what was saved. Every column of seeds.csv is compared
or must be blank. The items and causes behind it come from runs/e2-fresh/check.py. Rebuild
every look with runs/e2-found/check.py. No learner runs.

The error over the second half, the refusals, the full checks and the time exist only in what
the learner printed, and seeds.csv is only held against that. The other tables are not read.

Reads the fixed records of one phase and writes nothing. The only argument is the phase.
Runs only the generator built in this checkout.
"""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import csv
from functools import cache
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
names = ("drawers", "seed", "arm")
states = ("missing", "watching", "wrong", "inaccurate", "unread", "read")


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


@cache
def fresh():
    """The check that rebuilds the rows of items and causes. It loads this file, so this file
    can only load it once it has loaded itself."""
    return runpy.run_path("runs/e2-fresh/check.py")


def others(n, r, pin, data):
    """The columns of seeds.csv that the verdict does not need, for a run that did not fail."""
    kinds = fresh()["kinds"](n)
    items, causes = (list(rows.values()) for rows in fresh()["listed"](n, r))
    out = dict(failed_at=None, below=int(r["final"][1] < pin), causes=len(causes), second_half=r["selection"],
               refused=r["growth"]["refused"], full_checks=r["growth"]["full_checks"], seconds=r["processor_seconds"])
    for kind in ("convention", "sticking", "coin"):
        own = [v for v in items if v["kind"] == kind]
        out.update({kind: mean(d for d, k in zip(r["final"][6], kinds, strict=True) if k == kind), f"{kind}_items": len(own)})
        if kind != "coin":
            out.update({f"{kind}_copies": sum(v["copy"] for v in own), f"{kind}_item": mean(v["error"] for v in own) if own else None})
    out.update({state: sum(c["state"] == state for c in causes) for state in states})
    out.update({k: sum(v[k] or 0 for v in rows) for k, rows in (("known_at_last_check", causes), ("missed", items), ("extra", items))})
    out.update(unfinished=sum(v["looked"] is None for v in items), least_trained=min((c["trained"] for c in causes if c["items"]), default=None))
    half = doubling(r["blocks"])[-2][0]
    out["looked_by_half"] = len({v["part"] for v in items if v["kind"] != "coin" and v["looked"] is not None and v["looked"] <= half})
    # A learner whose items all come at the start has no step at which one arrives.
    batches = sorted({at for at, *_ in r["growth"]["events"]})
    steps = [at for at in batches if at > 0]
    before = dict(zip(batches, [0, *batches]))
    since = [sum(data.count(2*host + bit, before[at] + 1, at + 1) for bit in (0, 1)) for at, host, *_ in r["growth"]["events"]]
    noise = [b[4] for b in r["after"] if b[0] in steps]
    out.update(batches=len(batches), first_step=min(steps, default=None), last_step=max(steps, default=None),
               gap=median(b - a for a, b in zip(steps, steps[1:])) if len(steps) > 1 else None,
               since=mean(since) if steps else None, admitted_coin=mean(noise) if noise else None)
    return out


def columns(n, arm, r, pin, data, at):
    """Every column of seeds.csv for one run, given the step at which the clocks part."""
    own = read(n, r, pin)
    if own is None:
        return dict(failed_at=r["failed"])
    # Only the creation test matches labels, and only its clocks can part.
    fits = dict(matches=0, split=None) if arm == "supplied" else dict(matches=matches(data, r), split=at)
    return {**own, **others(n, r, pin, data), **fits}


def compare(row, own):
    """A row of seeds.csv against the same figures from the record. Every column is computed
    here, names the row or is blank."""
    unread = [k for k, text in row.items() if text != "" and k not in own and k not in names]
    if unread:
        raise ValueError(f"MISMATCH {unread} of {row['arm']} on {row['drawers']}-{row['seed']} unread")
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
                compare(saved[n, seed, arm], columns(n, arm, r, pin[n], stream, at))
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
