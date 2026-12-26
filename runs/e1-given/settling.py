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
HEADS = [(reads, correction) for reads in SETTINGS["reads"] for correction in (True, False)]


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
            manifest = json.loads((out / "manifest.json").read_text())
            manifest["blocks_csv"] = (out / "blocks.csv").read_text()
            runs.append(manifest)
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
        for start in range(0, len(CASES), 2):
            batch = CASES[start:start + 2]
            for record in pool.map(lambda case: run_seed(cache, revision, host, case), batch):
                print(json.dumps(record, separators=(",", ":")), flush=True)


def distance(arm):
    cells = arm["reachable_weights"]
    weights, settled = arm["weights"], arm["weights_settle"]
    value = math.dist([weights[i] for i in cells], [settled[i] for i in cells])
    if not (math.isfinite(value) and value > 0):
        raise ValueError("a rate requires a positive finite distance")
    return value


def checkpoint_arms(run):
    arms = {}
    for arm in run["arms"]:
        key = arm["reads"], arm.get("correction", True)
        if key in arms or arm["lambda"] != 0 or arm["step_size"] != "1/n":
            raise ValueError(f"unexpected arm for seed {run['seed']} at {run['steps']} steps")
        arms[key] = arm
    if arms.keys() != set(HEADS):
        raise ValueError(f"incomplete or unexpected arms for seed {run['seed']} at {run['steps']} steps")
    return arms


def rates(samples, first, last):
    span = math.log(LENGTHS[last] / LENGTHS[first])
    return [math.log(seed[first] / seed[last]) / span for seed in samples]


def summarize(records):
    keys = [[(r["world"], r["seed"], r["steps"]) for r in row["runs"]] for row in records]
    if keys != [[(world, seed, n) for n in LENGTHS] for world, seed in CASES]:
        raise ValueError("expected one complete series for each world and confirmation seed")

    distances = defaultdict(list)  # (world, reads, correction) -> one vector per seed
    gaps = defaultdict(lambda: defaultdict(list))
    for row in records:
        checkpoints = [checkpoint_arms(run) for run in row["runs"]]
        world = row["runs"][0]["world"]
        for reads, correction in HEADS:
            key = reads, correction
            distances[world, reads, correction].append([distance(arms[key]) for arms in checkpoints])
        for run, arms in zip(row["runs"], checkpoints):
            steps = run["steps"]
            for reads in SETTINGS["reads"]:
                gq, td = arms[reads, True], arms[reads, False]
                for action, target in gq["d_settles_by_first_action"].items():
                    values = [arm["d_last_half_by_first_action"][action] for arm in (gq, td)]
                    gaps[world, steps][reads, action].append((*values, target))

    print("Distance to settled weights on reachable cells, after the final update")
    print("Mean ± sample SD over seeds. Rates are seed medians [inclusive quartiles].")
    for world in SETTINGS["worlds"]:
        print(f"\n{world}")
        for reads, correction in HEADS:
            label = "GQ" if correction else "TD"
            samples = distances[world, reads, correction]
            short, long, whole = (rates(samples, i, j) for i, j in ((0, 1), (1, 2), (0, 2)))
            tolerance = SETTINGS["max_slope_change"]
            stable = abs(median(short) - median(long)) <= tolerance
            print(f"  {reads} ({label})")
            for n, values in zip(LENGTHS, zip(*samples)):
                print(f"    {n:>7d}: {mean(values):.5f} ± {stdev(values):.5f}")
            for i, j, values in ((0, 1, short), (1, 2, long), (0, 2, whole)):
                lo, _, hi = quantiles(values, method="inclusive")
                print(f"    {LENGTHS[i]:,}–{LENGTHS[j]:,}: {median(values):.3f} [{lo:.3f}, {hi:.3f}]")
            print(f"    Adjacent rates agree within {tolerance:.2f}." if stable
                  else f"    Adjacent rates differ by more than {tolerance:.2f}.")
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
