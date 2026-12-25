"""Summarise the minimal run across seeds, from each seed's manifest.

Run from the repository root: python3 runs/minimal-float-reset/table.py
"""

import glob
import json
import os

here = os.path.dirname(os.path.abspath(__file__))
per_arm = {}
exact = {}
seeds = sorted(glob.glob(os.path.join(here, "seed-*")),
               key=lambda d: int(d.rsplit("-", 1)[1]))
for folder in seeds:
    with open(os.path.join(folder, "manifest.json")) as f:
        manifest = json.load(f)
    for arm in manifest["arms"]:
        key = (arm["reads"], arm["step_size"])
        per_arm.setdefault(key, []).append(arm["d_reset_last_half"])
        exact[key] = arm["d_reset_exact"]

print(f"D on \"reset, see 1\" over the last half of each run, "
      f"{len(seeds)} seeds")
print(f"{'head reads':20s} {'step':5s} {'mean':>8s} {'min':>8s} {'max':>8s} "
      f"{'exact':>8s}")
for (reads, step), values in per_arm.items():
    print(f"{reads:20s} {step:5s} {sum(values) / len(values):8.4f} "
          f"{min(values):8.4f} {max(values):8.4f} {exact[(reads, step)]:8.4f}")
