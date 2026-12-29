"""Read only this experiment's structured settings and driver JSON.
In an exclusive checkout use real directories and fixed filenames under
runs/e0-td-net. Create absent files or overwrite single-link regular files.
Reject symlinks, FIFOs, devices and all other kinds. No descriptor paths
or user paths. After interruption --resume reuses complete seed JSON from
the same HEAD and command with unchanged inputs. Rerun without --resume
if files may have been edited. Rebuild the table after all seeds finish.
--offline runs no learner and calls neither Dune nor Git. It rebuilds the
table from the committed seed files and settings, and rejects a missing or
incomplete seed or files from more than one commit.
The published starts and the retention series use disjoint seed files.
The retention pilot alone decides which arms the fresh confirmation runs.
"""

import argparse
import io
import json
import math
from pathlib import Path
import platform
import runpy
import shlex
from statistics import mean, median
import subprocess


writers = runpy.run_path("runs/e1-items/table.py")
directory, output = writers["directory"], writers["output"]
root = directory(directory(Path("runs")) / "e0-td-net")
settings = json.loads((root / "settings.json").read_text())
arms = ("zero", "random", "fixed")
point = settings["compare_at"]


def complete(record, seed, names):
    ends = list(range(settings["block"], settings["steps"] + 1, settings["block"]))
    return (record["seed"] == seed and record["compare_at"] == point
            and [a["name"] for a in record["arms"]] == list(names)
            and all([b[0] for b in a["blocks"]] == ends for a in record["arms"]))


def run(seed, commit, resume, names=arms, mode=None):
    """Return one seed's record. Without a commit, only a saved one will do."""
    path = root / f"{seed}.json"
    cmd = ["dune", "exec", "--no-build", "td_net/e0_td_net.exe", "--", str(seed)]
    if mode is not None:
        cmd.append(mode)
    label = shlex.join(cmd)
    reuse = resume or commit is None
    if reuse and not path.is_symlink() and path.is_file() and path.stat().st_nlink == 1:
        try:
            record = json.loads(path.read_text())
        except json.JSONDecodeError:
            pass  # Interrupted write.
        else:
            if (commit in (None, record["commit"]) and record["command"] == label
                    and complete(record, seed, names)):
                return record
    if commit is None:
        raise SystemExit(f"MISMATCH missing or incomplete record {path}")
    print("Running seed", seed, flush=True)
    record = json.loads(subprocess.check_output(cmd))
    if not complete(record, seed, names):
        raise SystemExit(f"MISMATCH incomplete seed {seed}")
    record.update(commit=commit, command=label, host=platform.node())
    with output(path) as stream:
        # One block per line. Keep the OCaml column order in block_columns.
        results = record["arms"]
        metadata = {k: v for k, v in record.items() if k != "arms"}
        stream.write(json.dumps(metadata, indent=2)[:-2] + ',\n  "arms": [\n')
        for i, arm in enumerate(results):
            blocks = arm["blocks"]
            details = {k: v for k, v in arm.items() if k != "blocks"}
            stream.write("    " + json.dumps(details)[:-1] + ', "blocks": [\n')
            stream.write(",\n".join("      " + json.dumps(b) for b in blocks))
            stream.write("\n    ]}" + ("," if i + 1 < len(results) else "") + "\n")
        stream.write("  ]\n}\n")
    return record


def one_commit(records):
    commits = {r["commit"] for r in records}
    if len(commits) != 1:
        raise SystemExit(f"MISMATCH records from several commits {sorted(commits)}")


def write_table(name, summarize):
    """Finish the summary before opening the table, so a bad record leaves the old one."""
    text = io.StringIO()
    summarize(text)
    with output(root / name) as stream:
        stream.write(text.getvalue())


def scores(records, name, end=point, column="chosen"):
    return [a["blocks"][end // r["block"] - 1][r["block_columns"].index(column)]
            for r in records for a in r["arms"] if a["name"] == name]


def summary(records, table):
    def line(*args):
        print(*args, file=table)

    line("Confirmation seeds", len(records), "  Selected start", settings["selected"])
    line("Chosen-action MSE in the block ending at", point)
    line("arm     mean        median      min         max         <1e-6   mean float  mean reset")
    for name in arms:
        xs = scores(records, name)
        numbers = [mean(xs), median(xs), min(xs), max(xs)]
        split = [mean(scores(records, name, column="chosen_" + c)) for c in ("float", "reset")]
        line(f"{name:7}", *(f"{x:.5e}" for x in numbers), f"{sum(x < 1e-6 for x in xs):5}",
             *(f"{x:.5e}" for x in split))
    ratio = median(scores(records, settings["selected"])) / 1e-6
    line(f"Median / 1e-6 = {ratio:.3f}. Reaches plotted order or better: {ratio <= math.sqrt(10)}")
    line("\nMedian chosen-action MSE by block end")
    line("    end        zero      random       fixed")
    for end in (10000, 200000, 400000, 600000, 800000, 1000000, 1200000, point, settings["steps"]):
        line(f"{end:7}", *(f"{median(scores(records, name, end)):.5e}" for name in arms))
    line("\nMeans across seeds at comparison. Online pairs by floats since reset.")
    for name in arms:
        runs = [a for r in records for a in r["arms"] if a["name"] == name]
        line(name, "   k   oracle R       F          R")
        for k, rows in enumerate(zip(*(a["history"] for a in runs), strict=True)):
            line(f"{k:10}   {rows[0]['p']:.6f}",
                 *(f"{mean(row['mean'][i] for row in rows):.8f}" for i in (0, 1)))
        line("Frozen probe. Change in next R logit (k=2 minus k=1) from F and R")
        for bit in (0, 1):
            terms = [a["probes"][bit]["logit_terms"] for a in runs]
            line("reset bit", bit, *(f"{mean(x):.8g}" for x in zip(*terms)))
        for end in (0, point, settings["steps"]):
            rows = [a["initial_weights"] if not end else
                    next(s["after_weights"] for s in a["snapshots"] if s["update"] == end)
                    for a in runs]
            line(f"At {end:7} float matrix, R row:", *(f"{mean(x):.8g}" for x in zip(*[w[4:8] for w in rows])))


def peak(record, name):
    index = record["block_columns"].index("chosen")
    arm = next(a for a in record["arms"] if a["name"] == name)
    return max(b[index] for b in arm["blocks"])


def retention_summary(pilot, records, names, limit, table):
    def line(*args):
        print(*args, file=table)

    worst = peak(pilot, "published")
    second = scores([pilot], "published", end=2 * settings["block"])[0]
    line(f"Pilot seed {pilot['seed']}: worst published block {worst:.5e}. "
         f"Add late arm: {worst >= limit}.")
    line(f"Pilot published error in block two: {second:.5e}.")
    line("Confirmation seeds", len(records))
    line("\nEarly error, before the first reset. The blocks below leave these steps out.")
    line("Chosen-action MSE over the steps of each seed that has any (median, min, max across seeds)")
    line("arm       seeds  steps      median         min         max")
    for name in names:
        early = [a["before_first_reset"] for r in records for a in r["arms"] if a["name"] == name]
        early = [e for e in early if e["steps"]]
        xs = [e["chosen"] for e in early]
        line(f"{name:9} {len(early):5} {sum(e['steps'] for e in early):6}",
             *(f"{x:.5e}" for x in (median(xs), min(xs), max(xs))))
    line("\nLater drift. Chosen-action MSE by block end, from the first reset on"
         " (median, min, max across seeds)")
    line("arm             end      median         min         max")
    ends = (settings["block"], 800_000, point, settings["steps"])
    for name in names:
        for end in ends:
            xs = scores(records, name, end)
            line(f"{name:9} {end:9}", *(f"{x:.5e}" for x in (median(xs), min(xs), max(xs))))
        peaks = [peak(record, name) for record in records]
        line(f"{name}: {sum(p < limit for p in peaks)}/{len(peaks)} seeds below {limit:g} "
             f"in every block. Worst block {max(peaks):.5e}.")
        medians = [(median(scores(records, name, end)), end)
                   for end in range(settings["block"], settings["steps"] + 1, settings["block"])]
        (low, first), (high, last) = min(medians), max(medians)
        line(f"{name}: block medians from {low:.5e} at {first} to {high:.5e} at {last}.")

    line("\nMedian paired ratio to frozen at the final block")
    frozen_scores = scores(records, "fixed", end=settings["steps"])
    for name in names:
        if name != "fixed":
            paired = zip(scores(records, name, end=settings["steps"]), frozen_scores)
            line(f"{name:9} {median(x / y for x, y in paired):.5g}")

    line("\nFrozen probes from a neutral pair, reset bit 0, then successive floats.")
    line("Per-seed maximum absolute change among all weights, summarized across seeds.")
    line("R(k) is the prediction for a reset after k floats. The exact R(3) is 0.375, R(6) 0.3125.")
    line("F term is what the change in F from one float to two adds to the reset logit.")
    line("F term and R(3) are medians across seeds.")
    line("arm             end   weight change (median / max)    F term         R(3)"
         "        R(6) median / min / max")
    for name in names:
        runs = [a for r in records for a in r["arms"] if a["name"] == name]
        for end in (0, *ends):
            changes, terms, r3, r6 = [], [], [], []
            for arm in runs:
                initial = arm["initial_weights"]
                current = (next(s["after_weights"] for s in arm["snapshots"]
                                if s["update"] == end) if end else initial)
                changes.append(max(abs(v - w) for v, w in zip(current, initial)))
                probe = next(p["probes"][0] for p in arm["retention_probes"] if p["end"] == end)
                terms.append(probe["logit_terms"][0])
                r3.append(probe["pairs"][3][1])
                r6.append(probe["pairs"][6][1])
            line(f"{name:9} {end:9}",
                 *(f"{x:12.5g}" for x in (median(changes), max(changes), median(terms),
                                          median(r3), median(r6), min(r6), max(r6))))


def retention(commit, resume, pilot_only):
    plan = settings["retention"]
    names = ("published", "fixed")
    mode = "--retention"
    pilot = run(plan["pilot"], commit, resume, names, mode)
    worst = peak(pilot, "published")
    late = worst >= plan["limit"]
    print(f"Pilot processor seconds {pilot['processor_seconds']:.3f}. "
          f"Worst published block {worst:.5e}. Add late arm: {late}.", flush=True)
    if pilot_only:
        return
    if late:
        names = (*names, "late")
        mode = "--retention-late"
    records = [run(seed, commit, resume, names, mode) for seed in plan["confirmation"]]
    one_commit([pilot, *records])
    write_table("retention.txt", lambda table: retention_summary(
        pilot, records, names, plan["limit"], table))


def main():
    parser = argparse.ArgumentParser()
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--resume", action="store_true",
                        help="reuse complete seeds of this commit after an interruption")
    source.add_argument("--offline", action="store_true",
                        help="rebuild the table from the saved seeds and run nothing")
    series = parser.add_mutually_exclusive_group()
    series.add_argument("--develop", action="store_true")
    series.add_argument("--retention", action="store_true")
    series.add_argument("--retention-pilot", action="store_true")
    args = parser.parse_args()
    commit = None if args.offline else subprocess.check_output(
        ["git", "rev-parse", "HEAD"], text=True).strip()
    if args.retention or args.retention_pilot:
        retention(commit, args.resume, args.retention_pilot)
        return
    dev = [run(s, commit, args.resume) for s in settings["development"]]
    one_commit(dev)
    means = {n: mean(scores(dev, n)) for n in arms[:2]}
    selected = min(means, key=means.get)
    print("Development", means, "selected", selected, flush=True)
    if args.develop:
        return
    if selected != settings["selected"]:
        raise SystemExit("MISMATCH development selection")
    records = [run(s, commit, args.resume) for s in settings["confirmation"]]
    one_commit([*dev, *records])
    write_table("table.txt", lambda table: summary(records, table))


if __name__ == "__main__":
    main()
