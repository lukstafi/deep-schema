"""Only fixed paths in runs/e1-cells in a trusted exclusive checkout.
Use real directories or create missing ones. Create absent files or
replace single-link regular files. Reject links, FIFOs, devices and
all other kinds. No descriptor or user paths. Read only structured
settings and driver records. On interruption --resume reuses complete
seed files for the same commit and command. Keep inputs unchanged and
rerun in full if records may have been edited. Rebuild tables each time.
"""

import argparse
from collections import Counter
import json
from pathlib import Path
import platform
import runpy
import shlex
from statistics import mean, median, quantiles
import subprocess


writers = runpy.run_path("runs/e1-items/table.py")
directory, output = writers["directory"], writers["output"]
root = directory(directory(Path("runs")) / "e1-cells")
settings = json.loads((root / "settings.json").read_text())
cells = ("trace", "gru")


def hosts(records):
    counts = Counter(r.get("host") for r in records)
    labels = [f"{host} {counts[host]}" for host in sorted(h for h in counts if h is not None)]
    if None in counts:
        labels.append(f"archived (no host) {counts[None]}")
    return "Seeds by host: " + ", ".join(labels)


def run(args, world, seed, steps):
    path = root / f"{world}-{seed}.json"
    command = ["dune", "exec", "--no-build", "bin/e1_cells.exe", "--", "--seed", str(seed)]
    if world == "flip":
        command.append("--flip")
    for cell in cells:
        for step in steps[cell]:
            command.extend(["--" + cell, str(step)])
    label = shlex.join(command)
    if args.resume and not path.is_symlink() and path.is_file() and path.stat().st_nlink == 1:
        try:
            record = json.loads(path.read_text())
        except json.JSONDecodeError:
            pass  # Interrupted while writing this seed.
        else:
            if record["commit"] == args.commit and record["command"] == label:
                return record
    record = json.loads(subprocess.check_output(command))
    record.update(commit=args.commit, command=label, host=platform.node())
    with output(path) as stream:
        # One line per arm keeps its block sequences together.
        metadata = {k: v for k, v in record.items() if k != "arms"}
        stream.write(json.dumps(metadata, indent=2, allow_nan=False)[:-2] + ',\n  "arms": [\n')
        stream.write(",\n".join("    " + json.dumps(a, allow_nan=False) for a in record["arms"]))
        stream.write("\n  ]\n}\n")
    return record


def select(cell, scores):
    grid = list(scores)
    eligible = [step for step, score in scores.items() if score is not None]
    if not eligible:
        raise SystemExit(f"MISMATCH {cell} failed at every step")
    best = min(eligible, key=scores.get)
    i = grid.index(best)
    if (i == 0 or i == len(grid) - 1 or
            any(scores[k] is None or scores[k] <= scores[best]
                for k in (grid[i-1], grid[i+1]))):
        raise SystemExit(f"MISMATCH {cell} minimum at {best} is not bracketed")
    return best


def item_d(runs, cell, step):
    arms = [a for r in runs for a in r["arms"]
            if a["source"] == cell and a["initial"] == step]
    if any(a["failed"] is not None for a in arms):
        return None
    return mean(a["half"]["item"] for a in arms)


def develop(args):
    grid = settings["grid"]
    runs = {world: [run(args, world, seed, dict.fromkeys(cells, grid))
                    for seed in settings["development"]] for world in ("flip", "float-reset")}
    chosen = {"pooled": {}, "reset": {}}
    with output(root / "development.txt") as table:
        print("Mean last-half item D. A failure excludes the step from means using that run.", file=table)
        print("source  step       flip float/reset    pooled", file=table)
        for cell in cells:
            scores, reset = {}, {}
            for step in grid:
                flip = item_d(runs["flip"], cell, step)
                reset[step] = item_d(runs["float-reset"], cell, step)
                scores[step] = item_d(runs["flip"] + runs["float-reset"], cell, step)
                fields = [f"{v:10.7f}" if v is not None else "    failed"
                          for v in (flip, reset[step], scores[step])]
                print(f"{cell:6} {step:5g}", *fields, file=table)
            for target, values in (("pooled", scores), ("reset", reset)):
                chosen[target][cell] = select(cell, values)
                print(cell, target, "selected", chosen[target][cell], file=table)
        for world, records in runs.items():
            print(world, hosts(records), file=table)
    print("Selected", chosen, flush=True)
    return chosen


def spread(values):
    if len(values) < 2:
        return str(values[0]) if values else "—"
    return "/".join(f"{v:.5g}" for v in quantiles(values, n=4, method="inclusive"))


def confirm(args, chosen):
    steps = {cell: sorted({0.3, chosen["pooled"][cell], chosen["reset"][cell]}) for cell in cells}
    first, last = settings["confirmation"]
    runs = [run(args, "float-reset", seed, steps) for seed in range(first, last + 1)]
    graded = [r["arms"][0]["T"] for r in runs]
    baseline = [t for t in graded if t is not None]
    with output(root / "table.txt") as table:
        print(f"Float/reset, seeds {first} to {last}. Last-half means over completed runs.",
              "T quartiles among arrivals. Ratio of medians, then quartiles of paired T ratios.",
              "source  step done    item D    host D     wrong      loss   outside   n"
              "             T quartiles    ratio pairs  paired quartiles", sep="\n", file=table)
        for group in zip(*(r["arms"] for r in runs)):
            times = [a["T"] for a in group if a["T"] is not None]
            paired = [a["T"]/g for a, g in zip(group, graded) if a["T"] and g]
            ratio = f"{median(times)/median(baseline):.4f}" if times and baseline else "—"
            completed = [a["half"] for a in group if a["failed"] is None]
            metrics = ("item", "host", "wrong", "loss", "outside")
            scores = "".join(f"{mean(a[k] for a in completed):10.6f}" for k in metrics
                             ) if completed else "—"
            print(f"{group[0]['source']:6} {group[0]['initial']:5g} {len(completed):4}{scores}"
                  f" {len(times):3} {spread(times):24} {ratio:>7} {len(paired):5}  {spread(paired)}",
                  file=table)
        print(hosts(runs), file=table)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("commit")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--develop", action="store_true")
    args = parser.parse_args()
    chosen = develop(args)
    if not args.develop:
        if chosen != settings.get("selected"):
            raise SystemExit("MISMATCH selection differs from the frozen steps")
        confirm(args, chosen)
