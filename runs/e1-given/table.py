"""Summarise E1 with the questions given across seeds.

Usage: python3 runs/e1-given/table.py FOLDER [SEEDS_CSV]

FOLDER holds one seed-N folder for each seed, as bin/e1_given.exe writes
them. The table goes to standard output. With SEEDS_CSV, one line for
each seed and head is written there too.
"""

import csv
import glob
import json
import math
import os
import sys

folder = sys.argv[1]
seeds_csv = sys.argv[2] if len(sys.argv) > 2 else None

seeds = sorted(glob.glob(os.path.join(folder, "seed-*")),
               key=lambda d: int(d.rsplit("-", 1)[1]))
arms = {}      # key -> list of one record for each seed
settles = {}   # key -> the figures from the kernel, the same for every seed
rows = []
world = None
actions = None
for seed in seeds:
    with open(os.path.join(seed, "manifest.json")) as f:
        manifest = json.load(f)
    world = manifest["world"]
    for arm in manifest["arms"]:
        key = (arm["reads"], arm["question"], arm["lambda"], arm["step_size"])
        actions = list(arm["d_last_half_by_first_action"])
        arms.setdefault(key, []).append(arm)
        settles[key] = arm
        rows.append([manifest["seed"], manifest["stream_digest_md5"], *key,
                     arm["d_last_half"],
                     *(arm["d_last_half_by_first_action"][a] for a in actions),
                     arm.get("wrong_last_half", ""),
                     arm.get("log_loss_last_half", ""),
                     arm["outside_last_half"], arm["excess_last_half"],
                     arm["refused"]])

if seeds_csv:
    with open(seeds_csv, "w", newline="") as f:
        out = csv.writer(f, lineterminator="\n")
        out.writerow(["seed", "stream_digest_md5", "reads", "question",
                      "lambda", "step_size", "d", *("d_" + a for a in actions),
                      "wrong", "log_loss", "outside", "excess", "refused"])
        out.writerows(rows)


def stats(values):
    """Mean and its standard error, or None where one seed leaves no spread."""
    n = len(values)
    mean = sum(values) / n
    if n < 2:
        return mean, None
    return mean, math.sqrt(sum((v - mean) ** 2 for v in values) / (n - 1) / n)


def in_se(mean, se, target):
    return f"{(mean - target) / se:+7.1f}" if se else f"{'-':>7s}"


def se_text(se):
    return f"{se:8.1e}" if se is not None else f"{'-':>8s}"


def label(key):
    reads, question, lam, step = key
    return f"{reads:40s} {question:16s} {lam:<4g} {step:16s}"


head = f"{'head reads':40s} {'question':16s} {'λ':4s} {'step':16s}"
print(f"{world}: E1 with the questions given, {len(seeds)} seeds, the last "
      "half of each run")
print()
print("D, the mean over first actions. n counts the seeds; se is the standard")
print("error of the mean; settles is the D of the weights the head should")
print("settle at, from the kernel; the last column is the mean's distance from")
print("it in standard errors.")
print(f"{head} {'n':>3s} {'mean':>8s} {'se':>8s} {'settles':>8s} {'in se':>7s}")
for key, records in arms.items():
    mean, se = stats([r["d_last_half"] for r in records])
    target = settles[key]["d_settles"]
    print(f"{label(key)} {len(records):3d} {mean:8.5f} {se_text(se)} "
          f"{target:8.5f} {in_se(mean, se, target)}")

print()
print("D for each first action, the mean over seeds beside where it settles")
print(f"{head} " + " ".join(f"{a:>8s} {'settles':>8s}" for a in actions))
for key, records in arms.items():
    cells = []
    for a in actions:
        mean, _ = stats([r["d_last_half_by_first_action"][a] for r in records])
        cells.append(f"{mean:8.5f} "
                     f"{settles[key]['d_settles_by_first_action'][a]:8.5f}")
    print(f"{label(key)} " + " ".join(cells))

print()
print("One-step heads: the share of wrong calls about the next observation")
print("beside what the settled weights give, and the log loss")
print(f"{'head reads':40s} {'step':16s} {'wrong':>8s} {'se':>8s} "
      f"{'settles':>8s} {'in se':>7s} {'log loss':>9s}")
for key, records in arms.items():
    if "wrong_last_half" not in records[0]:
        continue
    mean, se = stats([r["wrong_last_half"] for r in records])
    loss, _ = stats([r["log_loss_last_half"] for r in records])
    target = settles[key]["wrong_settles"]
    print(f"{key[0]:40s} {key[3]:16s} {mean:8.4f} {se_text(se)} "
          f"{target:8.4f} {in_se(mean, se, target)} {loss:9.4f}")

print()
outside = max(r["outside_last_half"] for rs in arms.values() for r in rs)
excess = max(r["excess_last_half"] for rs in arms.values() for r in rs)
refused = sum(r["refused"] for rs in arms.values() for r in rs)
print("Answers are linear and can leave the unit interval. Where the exact")
print("answer is 0 or 1, any noise puts about half of them outside.")
print(f"Largest share outside in any head and seed: {outside:.4f}")
print(f"Largest mean distance outside in any head and seed: {excess:.5f}")
print(f"Answers refused for want of support, over all heads and seeds: "
      f"{refused}")
