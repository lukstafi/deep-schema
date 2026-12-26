"""Read the study's tagged CSV, the fixed settings and E3 logs and support CSV.

Trusted exclusive checkout only. Write only the numbered seed CSVs, table
and manifest in the existing real runs/e3-lag directory. Accept absent
outputs and single-link regular files. Refuse other kinds including links,
devices and FIFOs. No supplied paths, descriptors or concurrent changes.
After interruption use --resume at the same clean revision. Only a final
commit row marks a complete seed. Use the results only after a full success.
"""

import argparse
import csv
import io
import json
import stat
import subprocess
from collections import defaultdict
from fractions import Fraction
from pathlib import Path
from statistics import mean, pstdev

ROOT = Path("runs/e3-lag")
COLUMNS = {
    "log": "p calibration digest episodes",
    "score": "p method clock read mark first visits right support exact final D D_last outside_last wrong_last loss_last",
    "run": "ocaml processor_seconds steps_per_second peak_heap_bytes",
    "commit": "revision",
}


def check(path, kind):
    try:
        info = path.lstat()
    except FileNotFoundError:
        if kind == stat.S_ISREG:
            return
        raise
    if not kind(info.st_mode) or (kind == stat.S_ISREG and info.st_nlink != 1):
        raise ValueError(f"unexpected output kind at {path}")


def output(name):
    path = ROOT / name
    check(path, stat.S_ISREG)
    return path


def check_replay(rows, seed, group):
    directory = Path("runs/e3") / group
    with (directory / "logs.csv").open() as f:
        tapes = {Fraction(r["p"]): r for r in csv.DictReader(f)
                 if int(r["seed"]) == seed and r["tape"] != "new"}
    with (directory / "support.csv").open() as f:
        baseline = {(r["p"], r["mark"], r["first"]): r for r in csv.DictReader(f)
                    if int(r["seed"]) == seed and r["source"] == "history"
                    and r["lambda"] == "0" and r["continuation"] == "right"
                    and r["goal"] == "success"}
    for row in rows:
        if row[0] == "log":
            _, p, calibration, digest, stream = row
            old = tapes.pop(Fraction(p))
            if (calibration, digest, stream) != (old["calibration"], old["digest"], old["episodes"]):
                raise ValueError(f"stream mismatch {seed} {p}")
            row[-1] = ""  # Keep the original in E3.
        if row[0] == "score" and row[2:5] == ["GQ", "global", "first"]:
            score = dict(zip(COLUMNS["score"].split(), row[1:], strict=True))
            old = baseline.pop((score["p"], score["mark"], score["first"]))
            for key in ("visits", "right", "exact", "final", "D", "D_last", "outside_last"):
                if score[key] != old[key]:
                    raise ValueError(f"baseline mismatch {seed} {key} {score}")
            if (score["support"] == "ok") != (old["missing"] == "ok"):
                raise ValueError(f"support mismatch {seed} {score}")
    if baseline or tapes:
        raise ValueError(f"missing E3 scores {baseline.keys()}")


def seed_groups(settings):
    groups = {}
    for group in ("development", "replay", "confirmation"):
        first, last = settings[group]
        if first > last:
            raise ValueError(f"empty seed range for {group}")
        groups[group] = range(first, last + 1)
    used = set()
    for group, original in (("development", "development"), ("replay", "confirmation")):
        with (Path("runs/e3") / original / "logs.csv").open() as f:
            seeds = {int(r["seed"]) for r in csv.DictReader(f)}
        if not seeds.issuperset(groups[group]) or used.intersection(groups[group]):
            raise ValueError(f"E3 seed MISMATCH for {group}")
        used.update(seeds)
    if used.intersection(groups["confirmation"]):
        raise ValueError("fresh seed MISMATCH with E3")
    return groups


def run(seed, group, commit, resume, support):
    path = output(f"seed-{seed}.csv")
    if resume and path.exists():
        with path.open() as f:
            rows = list(csv.reader(f))
        if rows and rows[-1] == ["commit", commit]:
            return rows
    result = subprocess.run(["dune", "exec", "--no-build", "bin/e3_lag.exe", "--", str(seed), str(support)],
                            check=True, text=True, stdout=subprocess.PIPE)
    rows = list(csv.reader(io.StringIO(result.stdout)))
    if group != "confirmation":
        check_replay(rows, seed, "development" if group == "development" else "confirmation")
    rows.append(["commit", commit])
    with path.open("w", newline="") as f:
        csv.writer(f, lineterminator="\n").writerows(rows)
    return rows


def table(scores):
    # Match both contrasts within a seed. Seeds with one supported mark
    # count once, just like those with two.
    cells = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    for seed, r in scores:
        for first in ("all", r["first"]):
            key = r["p"], first, r["support"], r["method"]
            cells[key][seed][r["clock"], r["read"]].append(float(r["D_last"]))
    yield "p first support method marks seeds  global_first  global_pull  visits_first  visits_pull  step_gain  delay_gain"
    for key, seeds in sorted(cells.items()):
        marks = 0
        samples = []
        for arms in seeds.values():
            marks += len(arms["global", "first"])
            a, b, c, d = (mean(arms[clock, read]) for clock in ("global", "visits")
                          for read in ("first", "pull"))
            samples.append((a, b, c, d, a - c, a - b))
        values = [f"{mean(xs):.6g}±{pstdev(xs):.4g}" for xs in zip(*samples)]
        yield " ".join((*key, str(marks), str(len(seeds)), *values))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("commit")
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    check(ROOT.parent, stat.S_ISDIR)
    check(ROOT, stat.S_ISDIR)
    settings = json.loads((ROOT / "settings.json").read_text())
    lines, runs = [], []
    for group, seeds in seed_groups(settings).items():
        scores = []
        for seed in seeds:
            for tag, *fields in run(seed, group, args.commit, args.resume, settings["support"]):
                record = dict(zip(COLUMNS[tag].split(), fields, strict=True))
                if tag == "score":
                    scores.append((seed, record))
                if tag == "run":
                    runs.append({"seed": seed, **record})
                    print(group, seed, record["processor_seconds"], flush=True)
        lines.extend([group, *table(scores), ""])
    output("table.txt").write_text("\n".join(lines), encoding="utf-8")
    manifest = {
        "commit": args.commit,
        "command": "nice -n 15 opam exec -- sh runs/e3-lag/regenerate.sh",
        "settings": settings,
        "columns": COLUMNS,
        "stream_digest": "MD5 of E3 packed episodes. Blank streams refer to matching E3 digests.",
        "speed": "80000 scored log transitions per seed divided by CPU seconds for generation and all arms",
        "rejected": [],
        "runs": runs,
    }
    output("manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    main()
