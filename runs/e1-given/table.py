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
        step = arm["step_size"] + ("" if arm.get("correction", True) else " (TD)")
        key = (arm["reads"], arm["question"], arm["lambda"], step)
        actions = list(arm["d_last_half_by_first_action"])
        arm["seed"] = manifest["seed"]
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


def finite(value):
    """A run writes a number that does not exist as null."""
    return isinstance(value, (int, float)) and math.isfinite(value)


missing = []   # (seed, head, figure) for each figure a run could not give


def column(key, records, figure, read):
    """The finite values of one figure over seeds, noting the others."""
    values = []
    for r in records:
        v = read(r)
        if finite(v):
            values.append(v)
        else:
            missing.append((r["seed"], " | ".join(map(str, key)), figure))
    return values


def stats(values):
    """Mean and its standard error; None for each where there is no value,
    and for the error where one seed leaves no spread."""
    n = len(values)
    if n == 0:
        return None, None
    mean = sum(values) / n
    if n < 2:
        return mean, None
    return mean, math.sqrt(sum((v - mean) ** 2 for v in values) / (n - 1) / n)


def number(value, width, digits):
    return (f"{value:{width}.{digits}f}" if value is not None
            else f"{'-':>{width}s}")


def in_se(mean, se, target):
    return (f"{(mean - target) / se:+7.1f}" if mean is not None and se
            else f"{'-':>7s}")


def se_text(se):
    return f"{se:8.1e}" if se is not None else f"{'-':>8s}"


def label(key):
    reads, question, lam, step = key
    return f"{reads:40s} {question:16s} {lam:<4g} {step:16s}"


head = f"{'head reads':40s} {'question':16s} {'λ':4s} {'step':16s}"
print(f"{world}: E1 with the questions given, {len(seeds)} seeds, the last "
      "half of each run")
print()
print("D, the mean over first actions. n counts the seeds that gave a figure;")
print("se is the standard error of the mean; settles is the D of the weights")
print("the head should settle at, from the kernel; the last column is the")
print("mean's distance from it in standard errors. A dash marks what cannot be")
print("computed.")
print(f"{head} {'n':>3s} {'mean':>8s} {'se':>8s} {'settles':>8s} {'in se':>7s}")
for key, records in arms.items():
    values = column(key, records, "D", lambda r: r["d_last_half"])
    mean, se = stats(values)
    target = settles[key]["d_settles"]
    print(f"{label(key)} {len(values):3d} {number(mean, 8, 5)} {se_text(se)} "
          f"{target:8.5f} {in_se(mean, se, target)}")

print()
print("D for each first action, the mean over seeds beside where it settles")
print(f"{head} " + " ".join(f"{a:>8s} {'settles':>8s}" for a in actions))
for key, records in arms.items():
    cells = []
    for a in actions:
        mean, _ = stats(column(
            key, records, "D after " + a,
            lambda r, a=a: r["d_last_half_by_first_action"][a]))
        cells.append(f"{number(mean, 8, 5)} "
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
    mean, se = stats(column(key, records, "wrong calls",
                            lambda r: r["wrong_last_half"]))
    loss, _ = stats(column(key, records, "log loss",
                           lambda r: r["log_loss_last_half"]))
    target = settles[key]["wrong_settles"]
    print(f"{key[0]:40s} {key[3]:16s} {number(mean, 8, 4)} {se_text(se)} "
          f"{target:8.4f} {in_se(mean, se, target)} {number(loss, 9, 4)}")

print()


def largest(figure, field):
    """The largest value of a monitor over heads and seeds, and where."""
    best = None
    for key, records in arms.items():
        for v, r in zip(column(key, records, figure, lambda r: r[field]),
                        records):
            if best is None or v > best[0]:
                best = (v, key)
    return best


print("Answers are linear and can leave the unit interval. Over all first")
print("actions of a head, in one seed:")
for figure, field, digits in (("share outside", "outside_last_half", 4),
                              ("mean distance outside", "excess_last_half", 5)):
    best = largest(figure, field)
    if best:
        reads, question, lam, step = best[1]
        print(f"  largest {figure}: {best[0]:.{digits}f}, for the head that "
              f"reads the {reads}, on \"{question}\", λ = {lam:g}, step {step}")
refused = sum(r["refused"] for rs in arms.values() for r in rs)
print(f"Answers refused for want of support, over all heads and seeds: "
      f"{refused}")
if missing:
    print()
    print("Figures a run could not give, left out of the means above:")
    for seed, head, figure in sorted(set(missing)):
        print(f"  seed {seed}: {figure} of {head}")
