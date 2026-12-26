"""Run or tabulate E1's settling series from the checkout root.

Read only the series settings and generated manifests, or their saved
JSON Lines records. A cache belongs to one clean code revision and one
host. New seed records are published only after all three lengths
finish. A rerun with the same cache reuses those records.

The runner accepts a dedicated scratch directory, absent or a real
directory. Each seed destination must be absent or an existing regular
file with matching revision, host, world, seed and lengths. Other kinds
are refused. The runner writes the combined records to stdout.
"""

import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import json
import math
import os
from pathlib import Path
import platform
import stat
from statistics import mean, median, quantiles, stdev
import subprocess
import tempfile

from paired import print_pairs


SETTINGS = json.loads(Path(__file__).with_name("settling").joinpath("settings.json").read_text())
LENGTHS = SETTINGS["steps"]
FIRST, LAST = SETTINGS["confirmation_seeds"]
CASES = [(world, seed) for world in SETTINGS["worlds"] for seed in range(FIRST, LAST + 1)]


def run_seed(cache, revision, host, case):
    world, seed = case
    path = cache / f"{world.replace('/', '-')}-{seed}.json"
    try:
        kind = path.lstat().st_mode
    except FileNotFoundError:
        kind = None
    if kind is not None:
        if not stat.S_ISREG(kind):
            raise ValueError(f"expected a regular cache file at {path}")
        record = json.loads(path.read_text())
        keys = [(r["commit"], r["world"], r["seed"], r["steps"]) for r in record["runs"]]
        if record["host"] != host or keys != [(revision, world, seed, n) for n in LENGTHS]:
            raise ValueError(f"cache record at {path} belongs to another run")
        return record

    with tempfile.TemporaryDirectory(dir=cache) as scratch:
        runs = []
        for steps in LENGTHS:
            out = Path(scratch) / str(steps)
            subprocess.run(
                ["opam", "exec", "--", "nice", "-n", "15", "_build/default/bin/e1_given.exe",
                 "--settling", "--world", world, "--seed", str(seed), "--steps", str(steps),
                 "--block", str(steps // 2), "--commit", revision, "--out", str(out)],
                check=True, stdout=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
            )
            runs.append(json.loads((out / "manifest.json").read_text()))
        record = {"host": host, "runs": runs}
        ready = Path(scratch) / "seed.json"
        ready.write_text(json.dumps(record, separators=(",", ":")) + "\n")
        os.link(ready, path)
    return record


def run_series(cache):
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    if subprocess.check_output(["git", "status", "--porcelain"]):
        raise ValueError("run the study from a clean checkout")
    cache.mkdir(exist_ok=True)
    if not stat.S_ISDIR(cache.lstat().st_mode):
        raise ValueError(f"expected a real directory at {cache}")
    subprocess.run(["opam", "exec", "--", "dune", "build", "--build-dir", "_build",
                    "bin/e1_given.exe"], check=True, stdin=subprocess.DEVNULL)
    host = platform.node()
    with ThreadPoolExecutor(max_workers=2) as pool:
        for record in pool.map(lambda case: run_seed(cache, revision, host, case), CASES):
            print(json.dumps(record, separators=(",", ":")), flush=True)


def distance(arm):
    cells = arm["reachable_weights"]
    weights, settled = arm["weights"], arm["weights_settle"]
    value = math.dist([weights[i] for i in cells], [settled[i] for i in cells])
    if not (math.isfinite(value) and value > 0):
        raise ValueError("a rate requires a positive finite distance")
    return value


def summarize(records):
    keys = [[(r["world"], r["seed"], r["steps"]) for r in row["runs"]] for row in records]
    if keys != [[(world, seed, n) for n in LENGTHS] for world, seed in CASES]:
        raise ValueError("expected one complete series for each world and confirmation seed")

    distances = defaultdict(list)
    gaps = defaultdict(lambda: defaultdict(list))
    for row in records:
        for run in row["runs"]:
            world, steps = run["world"], run["steps"]
            pairs = defaultdict(dict)
            for arm in run["arms"]:
                reads, correction = arm["reads"], arm.get("correction", True)
                distances[world, reads, correction, steps].append(distance(arm))
                pairs[reads][correction] = arm
            for reads, pair in pairs.items():
                gq, td = pair[True], pair[False]
                for action, target in gq["d_settles_by_first_action"].items():
                    values = [arm["d_last_half_by_first_action"][action] for arm in (gq, td)]
                    gaps[world, steps][reads, action].append((*values, target))

    print("Distance to settled weights on reachable cells, after the final update")
    print("Mean ± sample SD over seeds. Rates are seed medians [inclusive quartiles].")
    for world in SETTINGS["worlds"]:
        print(f"\n{world}")
        for w, reads, correction, steps in distances:
            if w != world or steps != LENGTHS[0]:
                continue
            label = "GQ" if correction else "TD"
            samples = [distances[w, reads, correction, n] for n in LENGTHS]
            short, long = ([math.log10(a / b) for a, b in zip(left, right)]
                           for left, right in zip(samples, samples[1:]))
            whole = [(a + b) / 2 for a, b in zip(short, long)]
            stable = abs(median(short) - median(long)) <= SETTINGS["max_slope_change"]
            print(f"  {reads} ({label})")
            for n, values in zip(LENGTHS, samples):
                print(f"    {n:>7d}: {mean(values):.5f} ± {stdev(values):.5f}")
            for period, values in zip(("10k–100k", "100k–1M", "10k–1M"), (short, long, whole)):
                lo, _, hi = quantiles(values, method="inclusive")
                print(f"    {period:>9s}: {median(values):.3f} [{lo:.3f}, {hi:.3f}]")
            print("    Adjacent rates agree within 0.10." if stable
                  else "    Adjacent rates differ by more than 0.10.")
        for steps in LENGTHS:
            print(f"\n{world}, {steps} steps")
            print_pairs(gaps[world, steps])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("run").add_argument("cache", type=Path)
    commands.add_parser("table").add_argument("records", type=argparse.FileType())
    args = parser.parse_args()
    if args.command == "run":
        run_series(args.cache)
    else:
        summarize([json.loads(line) for line in args.records])
