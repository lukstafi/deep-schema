"""Read only the tagged CSV rows of bin/e3 and write two fixed record sets.

In this trusted checkout the two output folders may be absent or real
directories. Each named output may be absent or a single-link regular file.
Reject hard links, symlinks and all other kinds. No caller-supplied paths, descriptor paths
or concurrent changes. A failed run may leave partial records. Rerun
that set from clean code and use only a successful complete run.
"""

import csv
import io
import json
import stat
import subprocess
import sys
from collections import defaultdict
from pathlib import Path
from statistics import mean, median

COLUMNS = {
    "logs": "tape p calibration q_left q_right digest episodes",
    "support": ("p source lambda mark first continuation informed goal visits left right "
                "missing rho_cv exact final D D_last outside_last"),
    "coverage": "p source lambda cost choice regret",
    "decisions": "lambda study arm first sustained head_updates mean_regret final_regret",
    "blocks": "lambda study arm episode choice regret scores",
    "run": "ocaml processor_seconds steps_per_second peak_heap_bytes",
}
SETS = {"development": range(31, 34), "confirmation": range(1, 31)}


def groups(rows, *columns):
    result = defaultdict(list)
    for row in rows:
        result[tuple(row[c] for c in columns)].append(row)
    return sorted(result.items())


def stat_text(rows, column, statistic=mean):
    values = [float(r[column]) for r in rows if r[column]]
    return f"{statistic(values):.6g}" if values else "-"


def support_table(answers):
    yield "p source lambda rows refused D_last D_supported D_refused outside_last"
    for key, rows in groups(answers, "p", "source", "lambda"):
        supported = [r for r in rows if r["missing"] == "ok"]
        refused = [r for r in rows if r["missing"] != "ok"]
        yield " ".join((*key, str(len(rows)), str(len(refused)), stat_text(rows, "D_last"),
                        stat_text(supported, "D_last"), stat_text(refused, "D_last"),
                        stat_text(rows, "outside_last")))
    yield ""


def pair_table(answers):
    # Each target has one successor per initial cell. A coin needs both pulls.
    def pairs(r):
        if r["continuation"] == "coin":
            return min(int(r["left"]), int(r["right"]))
        return int(r[r["continuation"]])

    yield "Trained heads by required pairs (coin uses the smaller count), pooled over p."
    yield "source lambda target pairs rows visits rho_defined rho_cv D_success D_count"
    bands = [(0, 0), (1, 29), (30, 99), (100, 999), (1000, 10000)]
    for key, rows in groups(answers, "source", "lambda", "continuation"):
        for lo, hi in bands:
            part = [r for r in rows if lo <= pairs(r) <= hi]
            if not part:
                continue
            errors = [stat_text([r for r in part if r["goal"] == goal], "D_last")
                      for goal in ("success", "count")]
            defined = sum(bool(r["rho_cv"]) for r in part)
            yield " ".join((*key, f"{lo}-{hi}", str(len(part)), stat_text(part, "visits"),
                            str(defined), stat_text(part, "rho_cv"), *errors))
    yield ""


def table(data):
    rows = data["support"]
    yield "Trained heads (left, right, coin). Means include raw guesses."
    yield from support_table(rows)
    yield "Policy questions (left, right, informed). Means include raw guesses."
    fixed = [r for r in rows if r["continuation"] != "coin"]
    informed = [r for r in rows if r["informed"] == "true"]
    yield from support_table(fixed + informed)
    yield from pair_table(rows)
    yield "Full library decisions. Mean regret among supported decisions only."
    yield "p source lambda cost supported regret"
    for key, rows in groups(data["coverage"], "p", "source", "lambda", "cost"):
        valid = [r for r in rows if r["choice"] != "refused"]
        yield " ".join((*key, str(len(valid)), stat_text(valid, "regret")))
    yield ""
    yield "Median times among hits. Cost and control in episodes. Noise in replayed steps."
    yield "study lambda arm first_hits first sustained_hits sustained head_updates mean_regret"
    for key, rows in groups(data["decisions"], "study", "lambda", "arm"):
        fields = list(key)
        for col in ("first", "sustained"):
            fields += [str(sum(bool(r[col]) for r in rows)), stat_text(rows, col, median)]
        yield " ".join(fields + [stat_text(rows, "head_updates", median),
                                 stat_text(rows, "mean_regret")])


def check_path(path, kind):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return
    if not kind(info.st_mode) or (stat.S_ISREG(info.st_mode) and info.st_nlink != 1):
        raise ValueError(f"unexpected output kind at {path}")


def generate(commit, name):
    directory = Path("runs/e3") / name
    for part in (Path("runs"), Path("runs/e3"), directory):
        check_path(part, stat.S_ISDIR)
    directory.mkdir(exist_ok=True)
    data = {tag: [] for tag in COLUMNS}
    for seed in SETS[name]:
        result = subprocess.run(["dune", "exec", "--no-build", "bin/e3.exe", "--", str(seed)],
                                check=True, text=True, stdout=subprocess.PIPE)
        for tag, *fields in csv.reader(io.StringIO(result.stdout)):
            keys = ["seed", *COLUMNS[tag].split()]
            data[tag].append(dict(zip(keys, fields, strict=True)))
        print(name, seed, data["run"][-1]["processor_seconds"], flush=True)

    def output(filename):
        path = directory / filename
        check_path(path, stat.S_ISREG)
        return path.open("w", encoding="utf-8", newline="")

    for tag, rows in data.items():
        if tag != "run":
            with output(tag + ".csv") as out:
                writer = csv.DictWriter(out, fieldnames=rows[0], lineterminator="\n")
                writer.writeheader()
                writer.writerows(rows)
    with output("table.txt") as out:
        for line in table(data):
            print(line, file=out)
    manifest = {
        "commit": commit,
        "command": "opam exec -- sh runs/e3/regenerate.sh " + name,
        "workshops": "one fair convention per seed, fair marks, no delay",
        "episodes_per_tape": 10000,
        "tapes": "old and new uniform, then p(inspect)=p(left)=0.9, 0.99, 1",
        "stream_digest": "MD5 of packed episodes in logs.csv",
        "support": 30,
        "lambda": [0, 0.5, 1],
        "step": "0.1/(1+n/1000) from n=1, same for both vectors, initially zero",
        "cost": [0.2, 0.8],
        "noise": "cost 0.2, charge 1, q_left 0.1 on even seeds and 0.9 on odd, q_right complementary",
        "replay": "one pass in order, new clock for each arm, warm keeps both vectors",
        "parameters": "96 per head (12 cells x 4 actions x two weight vectors), 20000 updates per pass",
        "heads_per_lambda": {
            "support_per_source_and_p": 6,
            "decision_bank_reused_from_support": 4,
            "old_critic": 2,
            "continuing_critic_additional_pass": 2,
            "noise_additional": 2,
            "warm": 2,
            "fresh": 2,
        },
        "model": "8 successor/count entries and 16 pull success means, 20000 updates once",
        "speed": "100000 generated transitions per seed divided by processor seconds for all arms",
        "rejected": [],
        "runs": data["run"],
    }
    with output("manifest.json") as out:
        print(json.dumps(manifest, indent=2), file=out)


if __name__ == "__main__":
    _, revision, requested = sys.argv
    for group in SETS if requested == "all" else [requested]:
        if group not in SETS:
            raise ValueError("expected development, confirmation or all")
        generate(revision, group)
