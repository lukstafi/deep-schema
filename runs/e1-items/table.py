"""Run the E1 item comparison and summarize the driver's structured output.

Only the fixed record paths under runs/e1-items are written. In an exclusive
checkout, create absent directories, accept real directories, and create or
replace absent or single-link regular files. Reject links and other destination kinds.
There is no path argument. A rerun rebuilds the records from the start.
"""

import argparse
import csv
import json
import math
from pathlib import Path
from statistics import mean, stdev
import subprocess


def directory(path):
    if path.is_symlink() or (path.exists() and not path.is_dir()):
        raise ValueError(f"expected directory: {path}")
    path.mkdir(exist_ok=True)
    return path


def output(path):
    if path.is_symlink() or (path.exists() and
                             (not path.is_file() or path.stat().st_nlink != 1)):
        raise ValueError(f"expected single-link regular file: {path}")
    return path.open("w", encoding="utf-8", newline="")


def save_json(path, data):
    with output(path) as stream:
        json.dump(data, stream, indent=2, allow_nan=False)
        stream.write("\n")


def run(world, seed, *options):
    cmd = ["dune", "exec", "--no-build", "bin/e1_items.exe", "--",
           "--commit", args.commit,
           "--world", world, "--seed", str(seed), *options]
    return json.loads(subprocess.check_output(cmd))


def development():
    runs = [run(world, seed, "--develop")
            for world in worlds for seed in range(31, 34)]
    scores = {}
    for initial in runs[0]["cell_initial_steps"]:
        values = [s["item_d_last_half"] for r in runs for s in r["sources"]
                  if float(s["source"]) == initial]
        scores[initial] = mean(values) if None not in values else None
    best = min((v, k) for k, v in scores.items() if v is not None)[1]
    save_json(root / "development.json",
              dict(mean_item_d=scores, selected=best, runs=runs))
    print("Development means", scores, "selected", best, flush=True)
    return best


def summary(world, records, actions, sources):
    lines = [f"{world}, last 50,000 steps, 30 seeds, mean D over first actions",
             "SE is across seeds. A one-step head is identical at both lambdas.",
             "Wrong calls and log loss are on actions taken, for one-step heads only.",
             "A dash denotes an unavailable measure.", ""]
    fields = ["d", *("d_" + a for a in actions), "wrong", "log_loss",
              "outside", "excess", "item_d"]
    lines.append(f"{'source':40} {'question':15}  λ   n        SE" +
                 "".join(f"{k:>11}" for k in fields))
    missing = []
    for (source, question, lam), rows in records.items():
        values = [r["d"] for r in rows if r["d"] is not None]
        se = (f"{stdev(values)/math.sqrt(len(values)):9.2g}"
              if len(values) > 1 else f"{'-':>9}")
        line = f"{source:40} {question:15} {lam:2} {len(values):3} {se}"
        for key in fields:
            nums = [r[key] for r in rows if r.get(key) is not None]
            line += f"{mean(nums):11.7f}" if nums else f"{'-':>11}"
            for r in rows:
                if key in r and r[key] is None:
                    missing.append(f"Missing {key}, seed {r['seed']}, {source}, "
                                   f"{question}, lambda {lam}")
        lines.append(line)
    lines += ["", "One-step D from the kernel, by first action " + " ".join(actions)]
    for s in sources:
        if "one_step_kernel_d" in s:
            limits = s["one_step_kernel_d"]
            lines.append(f"{s['source']:40} " + " ".join(f"{x:.7f}" for x in limits))
    return "\n".join(lines + missing) + "\n"


def confirm(world, folder, step):
    records = {}
    curves = {}
    for seed in range(1, 31):
        r = run(world, seed, "--cell-step", str(step))
        blocks = []
        for s in r["sources"]:
            name = s["source"]
            curves.setdefault(name, []).append([x for x, in s.pop("wrong_blocks")])
            if "item_blocks" in s:
                for i, (x,) in enumerate(s.pop("item_blocks")):
                    blocks.append((i, name, "item", "", {"d": x}))
            for h in s["heads"]:
                for i, xs in enumerate(h.pop("blocks")):
                    blocks.append((i, name, h["question"], "/".join(map(str, h["lambda"])),
                                   dict(zip(h["whole"], xs, strict=True))))
                for lam in h["lambda"]:
                    key = name, h["question"], lam
                    row = {"seed": seed, "stream_digest_md5": r["stream_digest_md5"],
                           "source": name, "question": h["question"], "lambda": lam,
                           "step": h["step"], "refused": h["refused"], **h["last_half"]}
                    if "item_d_last_half" in s:
                        row["item_d"] = s["item_d_last_half"]
                    records.setdefault(key, []).append(row)
        if seed == 1:
            full = directory(folder / "seed-1")
            save_json(full / "manifest.json", r)
            with output(full / "summary.txt") as stream:
                print(world, "seed 1, last half, D over first actions", file=stream)
                for (name, question, lam), rows in records.items():
                    print(f"{name:40} {question:15} λ={lam} {rows[0]['d']}", file=stream)
            with output(full / "blocks.csv") as stream:
                keys = list(r["sources"][0]["heads"][0]["whole"])
                writer = csv.writer(stream, lineterminator="\n")
                writer.writerow(["first_step", "source", "question", "lambda", *keys])
                for i, name, question, lam, metrics in blocks:
                    writer.writerow([i * r["block"], name, question, lam,
                                     *(metrics.get(k) for k in keys)])
    with output(folder / "seeds.csv") as stream:
        keys = list(next(iter(records.values()))[0]) + ["item_d"]
        writer = csv.DictWriter(stream, keys, lineterminator="\n")
        writer.writeheader()
        for rows in records.values():
            writer.writerows(rows)
    with output(folder / "wrong.csv") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["first_step", *curves])
        for i in range(r["steps"] // r["wrong_block"]):
            writer.writerow([i * r["wrong_block"],
                             *(mean(seed[i] for seed in seeds) for seeds in curves.values())])
    table = summary(world, records, r["actions"], r["sources"])
    with output(folder / "table.txt") as stream:
        stream.write(table)
    print(table, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("commit")
    parser.add_argument("--confirm", type=float)
    args = parser.parse_args()
    root = directory(directory(Path("runs")) / "e1-items")
    worlds = ("flip", "float/reset")
    selected = development()
    if args.confirm is not None:
        if selected != args.confirm:
            raise SystemExit("development choice changed, check development.json")
        for world in worlds:
            confirm(world, directory(root / world.replace("/", "-")), selected)
