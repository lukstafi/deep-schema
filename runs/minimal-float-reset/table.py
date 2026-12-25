"""Summarise the minimal run across seeds, from each seed's blocks.csv.

Run from the repository root: python3 runs/minimal-float-reset/table.py
"""

import csv
import glob
import json
import os

here = os.path.dirname(os.path.abspath(__file__))
per_arm = {}
seeds = sorted(glob.glob(os.path.join(here, "seed-*")),
               key=lambda d: int(d.rsplit("-", 1)[1]))
for folder in seeds:
    with open(os.path.join(folder, "manifest.json")) as f:
        manifest = json.load(f)
    blocks = -(-manifest["steps"] // manifest["block"])
    sums = {}
    with open(os.path.join(folder, "blocks.csv")) as f:
        for row in csv.DictReader(f):
            if int(row["block"]) >= blocks // 2:     # the last half of the run
                key = (row["reads"], row["step_size"])
                steps, total = sums.get(key, (0, 0.0))
                n = int(row["steps"])
                sums[key] = (steps + n, total + n * float(row["d_reset"]))
    for key, (steps, total) in sums.items():
        per_arm.setdefault(key, []).append(total / steps)

print(f"D on \"reset, see 1\" over the last half of each run, {len(seeds)} seeds")
print(f"{'head reads':20s} {'step':5s} {'mean':>8s} {'min':>8s} {'max':>8s}")
for (reads, step), values in per_arm.items():
    print(f"{reads:20s} {step:5s} {sum(values) / len(values):8.4f} "
          f"{min(values):8.4f} {max(values):8.4f}")
