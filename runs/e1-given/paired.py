"""Print paired TD and GQ gaps from the last-half E1 tables.

Read the generated seeds.csv and its seed-1 manifest only. The manifest
names the two-step 1/n pairs and their kernel targets. No other rows
enter the comparison. The table is written to stdout.
"""

import argparse
import csv
import json
import math
from collections import defaultdict
from statistics import mean, stdev


def print_pairs(groups):
    print("Last-half D by first action on paired streams")
    print("Gap is |D − kernel D|. Δ gap is GQ gap minus TD gap within seed.")
    print("GQ/TD/tie count which gap is smaller. SD is over paired differences.")
    print(f"{'head reads':40s} {'action':>6s} {'GQ/TD/tie':>11s} "
          f"{'mean Δ gap':>11s} {'SD':>11s}")
    for (reads, action), pairs in groups.items():
        differences = [abs(gq - target) - abs(td - target) for gq, td, target in pairs]
        counts = [sum(d < 0 for d in differences), sum(d > 0 for d in differences),
                  differences.count(0)]
        counts = "/".join(map(str, counts))
        spread = f"{stdev(differences):.4g}" if len(differences) > 1 else "-"
        print(f"{reads:40s} {action:>6s} {counts:>11s} "
              f"{mean(differences):+11.4g} {spread:>11s}")


def legacy_pairs(csv_file, manifest):
    def head_key(arm):
        return arm["reads"], arm["question"], float(arm["lambda"])

    targets = {}
    for arm in manifest["arms"]:
        if arm["step_size"] == "1/n" and arm.get("correction") is False:
            targets[head_key(arm)] = arm["d_settles_by_first_action"]

    pairs = defaultdict(dict)
    seeds = set()
    for row in csv.DictReader(csv_file):
        seed, digest = int(row["seed"]), row["stream_digest_md5"]
        seeds.add(seed)
        key, step = head_key(row), row["step_size"]
        if key in targets and step in ("1/n", "1/n (TD)"):
            pair = pairs[seed, key]
            if step in pair:
                raise ValueError(f"duplicate paired row for seed {seed}, {key}, {step}")
            pair[step] = digest, row

    if not seeds or not targets:
        raise ValueError("need seeds and paired heads")
    groups = defaultdict(list)
    for seed in sorted(seeds):
        for key, actions in targets.items():
            pair = pairs[seed, key]
            if len(pair) != 2 or pair["1/n"][0] != pair["1/n (TD)"][0]:
                raise ValueError(f"missing or unmatched streams for seed {seed}, {key}")
            for action, target in actions.items():
                gq, td = (float(pair[step][1]["d_" + action]) for step in ("1/n", "1/n (TD)"))
                if not all(map(math.isfinite, (gq, td, target))):
                    raise ValueError(f"nonfinite D for seed {seed}, {key}, {action}")
                groups[key[0], action].append((gq, td, target))
    return groups


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("seeds_csv")
    parser.add_argument("manifest", type=argparse.FileType())
    args = parser.parse_args()
    with open(args.seeds_csv, newline="") as rows:
        print_pairs(legacy_pairs(rows, json.load(args.manifest)))
