"""The late climb of E2's sticking items at 64 drawers, then at 16. Read structured
settings, the E2 pins, JSON records and packed pairs. In an exclusive checkout write
fixed paths in runs/e2-climb only. Create missing directories and files, accept real
directories and replace single-link regular files. Refuse links, FIFOs, devices and
other kinds. No path arguments or descriptor paths. Keep inputs and records unedited.
Resume regenerates streams and repeats incomplete or mismatched jobs. Read tables only
after full success.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import platform
import runpy
from statistics import mean
import subprocess

recovery = runpy.run_path("runs/e2-recovery/study.py")
supplied, e2, best = recovery["supplied"], recovery["e2"], recovery["best"]
directory, save, git, digest = (e2[k] for k in ("directory", "save", "git", "digest"))
root = directory(Path("runs/e2-climb"))
settings = json.loads((root / "settings.json").read_text())
selection = root / "selection.json"
kinds = supplied["kinds"]
gaps = ("first", "quarter", "one", "later")
pins = {n: Fraction(p) for n, p in e2["pins"]().items()}
report = {int(n): seeds for n, seeds in settings["report"].items()}
grid = {f"fit-{c}-{limit}": (c, limit) for c in settings["c"] for limit in settings["limits"]}


def check_seeds(choose, report):
    if (list(choose) != [20031, 20032, 20033]
            or report != {64: list(range(20061, 20071)), 16: list(range(20071, 20081))}):
        raise ValueError("MISMATCH seed separation")


def model(n, fit, teacher="observed", delay=0, threshold=0):
    c, limit = fit
    return [recovery["exe"], "squares", str(c), limit, teacher, str(delay), str(threshold), str(n)]


def comparisons(n, seed, fit):
    choices = json.loads((supplied["root"] / f"selection-{n}.json").read_text())["choices"]
    step, = (c["step"] for c in choices if (c["arm"], c["multiple"]) == ("idle", 1))
    wait = dict(delay=settings["prefix_denominator"])
    learned = dict(wait, threshold=settings["threshold"])
    old = (0, "true")
    return {
        "idle": [e2["exe"], "--supplied", str(n), str(seed), str(65536*n), "idle", str(step), "diagnose"],
        "old": model(n, old, **learned), "old-given": model(n, old),
        "free-given": model(n, (0, "false")),
        "new": model(n, fit, **learned), "new-wait": model(n, fit, **wait),
        "new-given": model(n, fit), "new-input": model(n, fit, teacher="input")}


def anchor(seed, name, block):
    """The two recorded limits must repeat their recorded scores."""
    c, limit = grid[name]
    old = f"fit-{c}-{('false', 'true').index(limit)}"
    path = recovery["root"] / "choose" / str(seed) / f"{old}.json"
    record = json.loads(path.read_text())["result"]["blocks"][0]
    if record != {k: v for k, v in block.items() if k != "bias"}:
        raise ValueError("MISMATCH anchor " + name)


def batch(phase, n, seed, jobs, resume):
    folder = directory(directory(root / phase) / f"{n}-{seed}")
    generate = [e2["exe"], "--generate", str(n), "4", str(seed), str(65536*n)]
    data = subprocess.check_output(generate)
    sha = hashlib.sha256(data).hexdigest()
    if len(data) != 65536*n + 1:
        raise ValueError("MISMATCH length")
    stream = dict(command=generate, sha256=sha, code=code, host=e2["host_id"],
                  system=platform.system(), machine=platform.machine(),
                  ocaml=compiler, precision="float64")
    key = digest(stream)
    path = folder / "stream.json"
    if not resume or not e2["reusable"](path, key):
        save(path, dict(commit=commit, inputs=key, checksum=e2["checksum"](stream), result=stream))

    def run(job):
        name, command = job
        path = folder / f"{name}.json"
        inputs = digest([key, command])
        result = e2["reusable"](path, inputs) if resume else None
        if result is None:
            result = json.loads(subprocess.check_output(command, input=data))
            if result["stream_digest"] != hashlib.md5(data).hexdigest():
                raise ValueError("MISMATCH stream digest")
            save(path, dict(commit=commit, command=command, inputs=inputs, sha256=sha,
                            checksum=e2["checksum"](result), result=result))
        print(n, seed, name, result["processor_seconds"], result["failed"], flush=True)
        if result["failed"] is None:
            supplied["validate"](n, name, result["blocks"][0])
        return name, result

    with ThreadPoolExecutor(max_workers=2) as pool:
        return dict(pool.map(run, jobs.items()))


def miss(n, line, bound=False):
    """Largest distance from the true climb over 4N steps after a pull. With bound, keep
    the value from 0 to 1 at each step as the bounded rules do."""
    offset, slope = line
    value = truth = 1/n
    worst = 0
    for _ in range(4*n):
        value = offset + slope*value
        if bound:
            value = max(0, min(1, value))
        truth += (1-truth)/n
        worst = max(worst, abs(value-truth))
    return worst


def arrival(n, points):
    start = None
    for at, d in points:
        start = (start or at) if d < pins[n] else None
    return start


def row(n, seed, name, r):
    out = dict(drawers=n, seed=seed, arm=name, failed_at=r["failed"])
    if r["failed"] is not None:
        return out
    b, = r["blocks"]
    out.update(D=b["D"], below=int(b["D"] < pins[n]), coin=b["coin"])
    for k in kinds:
        out[k] = b[k]["head"]
        out[k+"_item"] = b[k]["item"]
    out.update(zip(gaps, (error for _, error in b["gaps"][1:]), strict=True))
    # The supplied control keeps its items in the block. It has no doubling grid, learns
    # no line between pulls and is given its grouping.
    learner = "items" in r
    if learner:
        out["arrival"] = arrival(n, r["grid"])
    out.update(zip((g+"_bias" for g in gaps), b["bias"][1:], strict=True))
    for k in kinds:
        items = [v for v in (r if learner else b)["items"] if v["kind"] == k]
        out[k+"_largest"] = max(v["largest"] for v in items)
        if learner:
            out[k+"_variance"] = max(v["variance"] for v in items)
            for label, op in (("missed", set.difference), ("extra", lambda a, b: b-a)):
                out[f"{k}_{label}"] = sum(len(op(set(v["true"]), set(v["selected"]))) for v in items)
    for name, bound in (("climbed", False), ("climbed_bounded", True)):
        out[name] = sum(miss(n, v["line"], bound) <= settings["climb_miss"] for v in items)
    out.update(items=len(items),
               accurate=sum(v["item"] < settings["item_cutoff"] for v in items))
    return out


def summarise(rows):
    """Means over the seeds of one arm. Counts are totals and extremes are maxima."""
    first = rows[0]
    out = dict(drawers=first["drawers"], arm=first["arm"], seeds=len(rows),
               failed=sum(r["failed_at"] is not None for r in rows))
    # A survivor mean could make an unstable update look successful.
    if out["failed"]:
        return out
    out.update(D_min=min(r["D"] for r in rows), D_max=max(r["D"] for r in rows))
    for k in first:
        values = [r[k] for r in rows]
        if k == "arrival":
            out["arrivals"] = sum(v is not None for v in values)
        elif k in ("below", "items", "climbed", "climbed_bounded", "accurate") or k.endswith(("_missed", "_extra")):
            out[k] = sum(values)
        elif k.endswith(("_largest", "_variance")):
            out[k] = max(values)
        elif k not in out and k not in ("seed", "failed_at"):
            out[k] = mean(values)
    return out


def verdict(n, s):
    met = s["failed"] == 0 and dict(
        mean=s["D"] < pins[n], seeds=2*s["below"] > s["seeds"], arrivals=2*s["arrivals"] > s["seeds"])
    return dict(conditions=met, all_met=bool(met) and all(met.values()))


def write(name, rows):
    with e2["output"](root / name) as f:
        writer = csv.DictWriter(f, dict.fromkeys(k for r in rows for k in r), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def choose(pilot, resume):
    seeds = settings["choose"]
    runs = []
    for seed in seeds:
        runs.append(batch("choose", 64, seed, {k: model(64, v) for k, v in grid.items()}, resume))
        for name, (_, limit) in grid.items():
            if limit in ("false", "true"):
                anchor(seed, name, runs[-1][name]["blocks"][0])
        if pilot:
            return
    fit = best(grid, [{k: r if r["failed"] is None else None for k, r in run.items()} for run in runs])
    learned = {"learned-check": model(64, fit["parameters"], delay=settings["prefix_denominator"],
                                      threshold=settings["threshold"])}
    for seed, run in zip(seeds, runs):
        run.update(batch("choose", 64, seed, learned, resume))
    write("choose.csv", [summarise([row(64, s, name, run[name]) for s, run in zip(seeds, runs)])
                         for name in runs[0]])
    save(selection, dict(code=code, seeds=seeds, fit=fit))


def tables(resume, fit):
    rows, summary = [], []
    for n, seeds in report.items():
        runs = [batch("report", n, s, comparisons(n, s, fit), resume) for s in seeds]
        for name in runs[0]:
            group = [row(n, s, name, run[name]) for s, run in zip(seeds, runs)]
            rows += group
            summary.append(summarise(group))
    write("seeds.csv", rows)
    write("table.csv", summary)
    save(root / "verdict.json", {str(s["drawers"]): verdict(s["drawers"], s)
                                 for s in summary if s["arm"] == "new"})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=["pilot", "choose", "report"], required=True)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    check_seeds(settings["choose"], report)
    inputs = ["lib", "bin/e2.ml", "bin/e2_recovery.ml", "bin/dune", "dune-project",
              "runs/e2/study.py", "runs/e2/settings.json", "runs/e1-items/table.py",
              "runs/e2-supplied/study.py", "runs/e2-supplied/selection-16.json",
              "runs/e2-supplied/selection-64.json", "runs/e2-recovery/study.py",
              "runs/e2-recovery/settings.json", "reference/expected.txt",
              *(str(root / p) for p in ("study.py", "settings.json", "regenerate.sh"))]
    if git("status", "--porcelain", "--", *inputs):
        parser.error("commit inputs first")
    commit = git("rev-parse", "HEAD")
    compiler = subprocess.check_output(["ocamlc", "-version"], text=True).strip()
    code = digest([git("ls-tree", "-r", "HEAD", "--", *inputs), compiler])
    if args.phase == "report":
        choice = json.loads(selection.read_text())
        recovery["committed"](choice, code, not git("status", "--porcelain", "--", str(selection)))
        tables(args.resume, choice["fit"]["parameters"])
    else:
        choose(args.phase == "pilot", args.resume)
