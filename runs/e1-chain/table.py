"""E1 records. Under the fixed runs/e1-chain directory, create missing
directories or use real ones. Create absent files or replace single-link
regular files. Reject symlinks, hard links, FIFOs, devices and all other
kinds. No descriptor paths. Trust the exclusive checkout.
No parsing of human-readable tables.
Without --cache an interrupted study starts again. With --cache each finished
seed also goes to that scratch directory, under the rules in runs/seed_cache.py,
and a restart runs the missing seeds and rebuilds every record.
"""

import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
import csv
from functools import partial
import json
from math import sqrt
import os
from pathlib import Path
import platform
import resource
import runpy
import shlex
from statistics import mean, median, quantiles, stdev
import subprocess
import time


writers = runpy.run_path("runs/e1-items/table.py")
directory, output, save = (writers[k] for k in ("directory", "output", "save_json"))
seed_cache = runpy.run_path("runs/seed_cache.py")
root = directory(directory(Path("runs")) / "e1-chain")
pilot = runpy.run_path("reference/pilot_chain.py")["run"]
worlds = ("flip", "float-reset")
seeds = range(1, 31)
development = range(31, 34)
# What this script writes. Everything else in the checkout is an input.
outputs = [f"{root}/{name}" for name in ("*.csv", "*.txt", "*-manifest.json", "development.json")]


def write(name, content):
    with output(root / name) as f:
        f.write(content)


def csv_file(name, rows):
    with output(root / name) as f:
        table = csv.DictWriter(f, list(dict.fromkeys(k for row in rows for k in row)),
                               lineterminator="\n")
        table.writeheader()
        table.writerows(rows)


def identity(commit, settings):
    # The pilot manifest names the Python version for all its seeds.
    return dict(commit=commit, host=platform.node(), python=platform.python_version(),
                settings=settings)


def keep(cache, name, job, produce):
    """Produce one job's record, through the cache (directory, identity) if there is one."""
    if cache is None:
        return produce()
    folder, shared = cache
    key = dict(shared, job=job)
    saved = seed_cache["cached"](folder / f"{name}.json", lambda r: r["key"] == key,
                                 lambda: dict(key=key, record=produce()))
    return saved["record"]


def run(cache, job):
    mode, seed, step = job
    cmd = [os.path.relpath(executable), "--seed", str(seed)]
    if mode in ("flip", "long"):
        cmd.append("--" + mode)
    if step:
        cmd += ["--gru", str(step)]

    def learn():
        r = json.loads(subprocess.check_output(cmd))
        r["command"] = shlex.join(cmd)
        return r

    return keep(cache, f"{mode}-{seed}", cmd[1:], learn)


def replicate(cache, seed):
    arms, steps = [(1, .005), (4, .005), (4, .02)], 1_500_000
    return keep(cache, f"pilot-{seed}", dict(seed=seed, arms=[list(a) for a in arms], steps=steps),
                lambda: replicate_arms(seed, arms, steps))


def replicate_arms(seed, arms, steps):
    records = []
    for size, rate in arms:
        row = dict(seed=seed, size=size, step=rate, steps=steps)
        start = time.process_time()
        blocks = pilot(size, row["steps"], rate, seed=seed, stats=row)
        seconds = time.process_time() - start
        row.update(processor_seconds=round(seconds, 3),
                   steps_per_second=round(row["steps"]/seconds),
                   process_peak_rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        row.update({f"block{i}": v for i, v in enumerate(blocks, 1)})
        records.append(row)
    return records


def se(xs):
    return stdev(xs) / sqrt(len(xs)) if len(xs) > 1 else None


def single_pilot(cache):
    cmd = ["python3", "reference/pilot_chain.py"]
    return keep(cache, "pilot", cmd, lambda: subprocess.check_output(cmd, text=True))


def reproduce(workers, cache):
    write("pilot.txt", single_pilot(cache))
    with ProcessPoolExecutor(workers) as pool:
        rows = [r for group in pool.map(partial(replicate, cache), seeds) for r in group]
    csv_file("pilot.csv", rows)
    lines = ["Python pilot, 30 seeds. Reset item D per 300,000 steps.",
             "size step     block1    block2    block3    block4    block5    SE(last)  last change ± SE"]
    for i in range(3):
        group = rows[i::3]
        blocks = [[r[f"block{j}"] for r in group] for j in range(1, 6)]
        diff = [r["block5"] - r["block4"] for r in group]
        lines.append(f"{group[0]['size']:4} {group[0]['step']:.3f} " +
                     " ".join(f"{mean(b):.8f}" for b in blocks) +
                     f" {se(blocks[-1]):.2g} {mean(diff):+.2g} ± {se(diff):.2g}")
    write("pilot-summary.txt", "\n".join(lines)+"\n")


def develop(learn, commit):
    runs = list(learn([(w, i, None) for w in worlds for i in development]))
    scores = defaultdict(list)
    for r in runs:
        for a in r["arms"]:
            del a["wrong100"], a["blocks"]
            if a["name"].startswith("gru/"):
                scores[a["name"]].append(a["half"]["item0"])
    means = {key: mean(values) for key, values in scores.items() if None not in values}
    best = float(min(means, key=means.get).split("/")[1])
    print("GRU", means, "selected", best, flush=True)
    save(root/"development.json", dict(commit=commit, means=means, selected=best, runs=runs))
    return best


def times(rows, key):
    ts = [r[key] for r in rows if r[key] is not None]
    if not ts:
        return "0 —"
    if len(ts) == 1:
        return f"1 {ts[0]}"
    q = quantiles(ts, n=4, method="inclusive")
    return f"{len(ts)} " + "/".join(f"{x:g}" for x in q)


def uncertainty(values):
    return f"{se(values):9.2g}" if len(values) > 1 else "        —"


def summarize(groups, long):
    lines = ["30 seeds. Last-half D. SE across seeds. Item is the raw first prediction.",
             "T in steps, count and quartiles among arrivals. — means unavailable.",
             "source                       n    host D       SE      mean D     item D    SE(item)   T(host)                 T(mean)"]
    for name, group in groups.items():
        good = [r for r in group if r["failed"] is None]
        if len(good) < len(group):
            lines.append(f"{name} failures (seed, step) " +
                         str([(r["seed"], r["failed"]) for r in group if r["failed"] is not None]))
        if not good:
            continue
        host = [r["host"] for r in good]
        items = [r["item0"] for r in good if "item0" in r]
        line = (f"{name:27} {len(good):2} {mean(host):.8f} {uncertainty(host)} "
                f"{mean(r['mean'] for r in good):.8f} ")
        line += f"{mean(items):.8f} {uncertainty(items)}" if items else "        —          —"
        if long:
            line += f"   below 0.0012: {sum(v < .0012 for v in items)}" if "/4/" in name else ""
            line += f"   final 50k item D: {mean(r['last_item'] for r in good):.8f}"
        else:
            line += f"   {times(good, 'T'):23} {times(good, 'T_mean')}"
        lines.append(line)
    return lines


def growth(groups, verdicts):
    lines = ["", "Reference verdicts on the designated hosts, seeds firing / 30"]
    for k in verdicts[0]:
        if k != "seed":
            lines.append(f"{k:13} {sum(row[k] is not None for row in verdicts)}")
    lines += ["", "All roots compete. Total creations across 30 seeds. ΔD is paired mean host D change.",
              "source            requests refused made constant dependent  fr fffr   ΔD vs 0.1    ΔD vs cap1"]
    for name, rows in groups.items():
        if "made" not in rows[0]:
            continue
        def diff(other):
            deltas = [a["host"] - b["host"] for a, b in zip(rows, groups[other], strict=True)
                      if a["failed"] is None and b["failed"] is None]
            return mean(deltas) if deltas else float("nan")
        totals = [sum(r[k] for r in rows) for k in
                  ("requests", "refused", "made", "constant", "dependent", "extended", "complete")]
        lines.append(f"{name:17} " + " ".join(f"{v:6}" for v in totals) +
                     f" {diff('share/0.1'):+.8f} {diff('cap1'):+.8f}")
    return lines


def record(learn, mode, step, commit):
    long = mode == "long"
    groups, curves = defaultdict(list), defaultdict(list)
    manifests, verdicts, blocks, events = [], [], [], []
    for r in learn([(mode, i, step) for i in seeds]):
        seed = r["seed"]
        if not long:
            verdicts.append(dict(seed=seed, **r["verdicts"]))
        for a in r["arms"]:
            name = a["name"]
            b = a.pop("blocks")
            curves[name].append(a.pop("wrong100"))
            row = dict(seed=seed, source=name, failed=a["failed"], T=a["T"],
                       T_mean=a["T_mean"], **a["half"])
            if long:
                row["last_item"] = b["item0"][-1]
            if "events" in a:
                made = a["events"]
                paths = {e["path"]: e["at"] for e in made}
                assert len(paths) == len(made)
                for e in made:
                    events.append(dict(seed=seed, source=name, **e))
                row.update(made=len(made), refused=a["refused"],
                           requests=sum(e["requests"] for e in made)+a["refused"],
                           constant=sum(e["kind"] == "constant" for e in made),
                           dependent=sum(e["kind"] == "dependent" for e in made),
                           extended=int("fr" in paths), complete=int("fffr" in paths))
            groups[name].append(row)
            for key, values in b.items():
                if seed == 1 or key in ("host", "mean", "item0"):
                    blocks.append(dict(seed=seed, source=name, metric=key,
                                       **{str(i+1): v for i, v in enumerate(values)}))
            if seed != 1:
                del a["whole"], a["half"]
        manifests.append(r)
    save(root/f"{mode}-manifest.json", dict(commit=commit, runs=manifests))
    csv_file(f"{mode}-seeds.csv", [r for group in groups.values() for r in group])
    csv_file(f"{mode}-blocks.csv", blocks)
    lines = summarize(groups, long)
    if not long:
        csv_file(f"{mode}-events.csv", events)
        csv_file(f"{mode}-verdicts.csv", verdicts)
        lines += growth(groups, verdicts)
    wrong = []
    for i in range(manifests[0]["steps"]//100):
        row = dict(first_step=i*100)
        for name, curves_by_seed in curves.items():
            vs = [curve[i] for curve in curves_by_seed]
            row[name] = mean(vs) if None not in vs else None
        wrong.append(row)
    csv_file(f"{mode}-wrong.csv", wrong)
    write(f"{mode}.txt", "\n".join(lines)+"\n")
    print(mode, "complete", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("commit")
    parser.add_argument("--confirm", action="store_true")
    parser.add_argument("--workers", type=int, default=2 if platform.system() == "Darwin" else 5,
                        help="maximum concurrent learners (default: 2 on macOS, 5 elsewhere)")
    parser.add_argument("--cache", type=Path,
                        help="keep finished seeds in this directory outside the checkout")
    args = parser.parse_args()
    if args.workers < 1:
        parser.error("--workers must be a positive integer")
    settings = json.loads((root/"settings.json").read_text())
    cache = None
    if args.cache:
        seed_cache["prepare"](args.cache, outputs)
        cache = args.cache, identity(args.commit, settings)
    # Even --no-build takes the build directory lock. Ask Dune once before
    # launching the seeds in parallel.
    executable = subprocess.check_output(
        ["dune", "exec", "--no-build", "bin/e1_chain.exe", "--", "--print-path"],
        text=True).rstrip("\n")
    with ThreadPoolExecutor(args.workers) as pool:
        learn = partial(pool.map, partial(run, cache))
        step = develop(learn, args.commit)
        if args.confirm:
            if step != settings["gru_step"]:
                raise SystemExit("development choice changed")
            for mode in (*worlds, "long"):
                record(learn, mode, step, args.commit)
    if args.confirm:
        reproduce(args.workers, cache)
        save(root/"pilot-manifest.json", dict(commit=args.commit, python=platform.python_version(),
             command="python3 runs/e1-chain/table.py <commit> --confirm",
             digest="MD5 of one byte per step, 2*reset + observation",
             peak="worker process high water RSS, KiB on Linux"))
