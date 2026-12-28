"""Paired development runs from the exclusive checkout root. Read the E2
settings, threshold pins and driver JSON as in study.py. Keep only the
generator command and digest, never the stream. Fixed paths under runs/e2-reach
only. Create missing directories or use real ones. Create absent files or
replace single-link regular files. Refuse symlinks, FIFOs, devices and other
kinds. No caller paths or descriptor destinations.

After interruption use --resume on the same commit with unedited records.
Regenerate every stream and reuse only complete matching arms. A single
--seed runs the primary pair only. Read the table only after a successful
full run. The split follows only a net gain in sticking coverage.
"""
import argparse
import csv
import hashlib
from pathlib import Path
from statistics import mean
import subprocess
import sys

sys.path.insert(0, "runs/e2")
import study
import tables

root = study.directory(Path("runs/e2-reach"))
n, group, steps = 64, 4, 64 * 65536
seeds = (20031, 20032, 20033)


def generate(seed):
    folder = study.directory(root / str(seed))
    command = [study.exe, "--generate", str(n), str(group), str(seed), str(steps)]
    data = subprocess.check_output(command)
    if len(data) != steps + 1:
        raise ValueError("MISMATCH stream length")
    study.save(folder / "stream.json", dict(command=command, commit=study.commit,
               sha256=hashlib.sha256(data).hexdigest(), precision="float64"))
    return n, group, seed, steps, data, folder


def pair(stream, sources):
    seed = stream[2]
    choice = study.config["selected"][str(n)]
    for source in sources:
        spec = ("q2", source, "parallel", 2*n, *choice["schedule"], choice["item"])
        _, result = study.job(stream, spec)
        if result["failed"] is not None:
            raise ValueError(f"failed arm saved: {seed} {source}")
        _, _, _, live = tables.coverage(n, group, result["growth"])
        parts = list(tables.layout(n, group))
        for kind in ("convention", "sticking", "coin"):
            indices = [i for i, (k, _) in enumerate(parts) if k == kind]
            found = [i for i in indices if live[i]]
            items = sum(len(live[i]) for i in indices)
            yield dict(seed=seed, arm=source, kind=kind, total=len(indices),
                       found=len(found), parts=" ".join(map(str, found)), items=items,
                       duplicates=items-len(found),
                       D_kind=mean(result["final"][6][i] for i in indices),
                       D=result["final"][1], T=result["T"], fits=result["test_fits"],
                       initial_weights=result["test_initial"], final_weights=result["test_weights"])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--seed", type=int, choices=seeds)
    args = parser.parse_args()
    if study.git("status", "--porcelain", "--", "lib", "bin", "dune-project",
                 "reference/expected.txt", "runs/e2/settings.json", "runs/e2/*.py",
                 "runs/e1-items/table.py", "runs/e2-reach/*.py", "runs/e2-reach/*.sh"):
        parser.error("commit inputs first")
    # Use the same arm runner, input checks and cache as stage 1.
    args.phase = "development"
    study.args = args
    study.commit = study.git("rev-parse", "HEAD")
    study.code = study.digest([study.commit, subprocess.check_output(
        ["ocamlc", "-version"], text=True).strip()])
    study.thresholds = study.pins()
    rows = []
    streams = [generate(seed) for seed in ([args.seed] if args.seed else seeds)]
    for stream in streams:
        rows.extend(pair(stream, ("residual", "residual-long")))
    if args.seed:
        return

    def sticking(arm):
        return sum(r["found"] for r in rows if r["kind"] == "sticking" and r["arm"] == arm)

    if sticking("residual-long") > sticking("residual"):
        for stream in streams:
            rows.extend(pair(stream, ("residual-age", "residual-slow")))
    with study.output(root / "table.csv") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
