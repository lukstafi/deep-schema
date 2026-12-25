"""Summarise the minimal run across seeds, from each seed's manifest.

Run from the repository root: python3 runs/minimal-float-reset/table.py
A folder of seeds other than this one can be given as an argument.
"""

import glob
import json
import math
import os
import sys

here = os.path.dirname(os.path.abspath(__file__))
folder = sys.argv[1] if len(sys.argv) > 1 else here
per_arm = {}
exact = {}
seeds = sorted(glob.glob(os.path.join(folder, "seed-*")),
               key=lambda d: int(d.rsplit("-", 1)[1]))
for seed in seeds:
    with open(os.path.join(seed, "manifest.json")) as f:
        manifest = json.load(f)
    for arm in manifest["arms"]:
        key = (arm["reads"], arm["step_size"])
        per_arm.setdefault(key, []).append(arm["d_reset_last_half"])
        exact[key] = arm["d_reset_exact"]

n = len(seeds)
print(f"D on \"reset, see 1\" over the last half of each run, {n} seeds")
print("se is the standard error of the mean; the last column is the mean's")
print("distance from the exact figure in standard errors")
print(f"{'head reads':20s} {'step':5s} {'mean':>8s} {'min':>8s} {'max':>8s} "
      f"{'se':>8s} {'exact':>8s} {'in se':>6s}")
for (reads, step), values in per_arm.items():
    mean = sum(values) / n
    se = math.sqrt(sum((v - mean) ** 2 for v in values) / (n - 1) / n)
    print(f"{reads:20s} {step:5s} {mean:8.5f} {min(values):8.5f} "
          f"{max(values):8.5f} {se:8.5f} {exact[(reads, step)]:8.5f} "
          f"{(mean - exact[(reads, step)]) / se:+6.1f}")
