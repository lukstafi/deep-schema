"""One grouping test for E2 at 16 and 64 drawers, and its count at 256. Read structured
settings, the E2 pins, JSON records and packed pairs. In an exclusive checkout write
fixed paths in runs/e2-grouping only. Create missing directories and files, accept real
directories and replace single-link regular files. Refuse links, FIFOs, devices and
other kinds. No path arguments or descriptor paths. Keep inputs and records unedited.
Resume regenerates streams and repeats incomplete or mismatched jobs. Read tables only
after full success.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess

spec = importlib.util.spec_from_file_location("climb", "runs/e2-climb/study.py")
climb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(climb)
e2, kinds = climb.e2, climb.kinds
directory, save, git, digest = (e2[k] for k in ("directory", "save", "git", "digest"))
# The late climb's runner and tables serve here with this study's folder.
root = climb.root = directory(Path("runs/e2-grouping"))
settings = json.loads((root / "settings.json").read_text())
selection = root / "selection.json"
exe = "_build/default/bin/e2_grouping.exe"
fit = json.loads(Path("runs/e2-climb/selection.json").read_text())["fit"]["parameters"]
grid = [f"{test}:{reach}" for test in settings["tests"] for reach in settings["reaches"]]
report, count = ({int(n): seeds for n, seeds in settings[k].items()} for k in ("report", "count"))
wait = settings["waits"][0]


def check_seeds(choose, report, count):
    if (list(choose) != [20031, 20032, 20033]
            or report != {64: list(range(20081, 20091)), 16: list(range(20091, 20101))}
            or count != {256: list(range(20131, 20136))}):
        raise ValueError("MISMATCH seed separation")


def arms(rule):
    """The two parts of the choice, each alone and both together."""
    test, reach = rule.rsplit(":", 1)
    old, short = settings["tests"][0], settings["reaches"][0]
    return {"old": f"{old}:{short}", "window": f"{old}:{reach}",
            "evidence": f"{test}:{short}", "new": rule}


def comparisons(n, rule):
    jobs = {name: climb.model(n, fit, delay=wait, threshold=r) for name, r in arms(rule).items()}
    return dict(jobs, wait=climb.model(n, fit, delay=wait))


def counted(phase, n, seed, waits, rules):
    folder = directory(directory(root / phase) / f"{n}-{seed}")
    command = [exe, str(n), str(seed), ",".join(map(str, waits)), *rules]
    path, inputs = folder / "count.json", digest([climb.code, command])
    # A count is cheap, so repeat it even on resume and keep a record that agrees.
    result = json.loads(subprocess.check_output(command))
    if result != e2["reusable"](path, inputs):
        save(path, dict(commit=climb.commit, command=command, inputs=inputs,
                        checksum=e2["checksum"](result), result=result))
    print(n, seed, "counted", flush=True)
    return result


def counts(phase, sizes, waits, rules):
    jobs = [(phase, n, s, waits, rules) for n, seeds in sizes.items() for s in seeds]
    with ThreadPoolExecutor(max_workers=2) as pool:
        found = list(pool.map(lambda job: counted(*job), jobs))
    return {job[1:3]: r for job, r in zip(jobs, found)}


def score(found, rule, wait):
    """Wrong pulls over pulls that matter at each size, summed over the sizes."""
    total = Fraction(0)
    for n in sorted({n for n, _ in found}):
        parts = [r["waits"][str(wait)][rule][k] for (m, _), r in found.items() if m == n for k in kinds]
        total += Fraction(sum(len(p["missed"]) + len(p["extra"]) for p in parts),
                          sum(p["true"] for p in parts))
    return total


def best(found, rules, waits):
    scores = {rule: [score(found, rule, w) for w in waits] for rule in rules}
    return dict(scores={k: list(map(float, v)) for k, v in scores.items()},
                winner=min(rules, key=scores.get))


def count_rows(found, waits, names):
    """Totals over the seeds of one size. Weakest and strongest are extremes."""
    rows = []
    for n in sorted({n for n, _ in found}):
        for w in waits:
            for name, rule in names.items():
                for k in kinds:
                    parts = [r["waits"][str(w)][rule][k] for (m, _), r in found.items() if m == n]
                    rows.append(dict(
                        drawers=n, wait=w, arm=name, rule=rule, kind=k, seeds=len(parts),
                        true=sum(p["true"] for p in parts),
                        missed=sum(len(p["missed"]) for p in parts),
                        short=sum(p["short"] for p in parts),
                        extra=sum(len(p["extra"]) for p in parts),
                        weakest=min(p["weakest"] for p in parts),
                        strongest=max(p["strongest"] for p in parts)))
    return rows


def same_masks(n, data, counted, rules, runs):
    """The learner must select what the count alone selected, on the same pairs."""
    wide = b"".join(p.to_bytes(2, "little") for p in data[:65536*n//wait + 1])
    if hashlib.md5(wide).hexdigest() != counted["prefix_digest"]:
        raise ValueError("MISMATCH prefix digest")
    for name, rule in rules.items():
        parts = counted["waits"][str(wait)][rule].values()
        wrong = {tuple(p) for part in parts for p in part["missed"] + part["extra"]}
        for item in runs[name]["items"]:
            differs = set(item["true"]) ^ set(item["selected"])
            if differs != {a for h, a in wrong if h == item["host"]}:
                raise ValueError(f"MISMATCH {name} mask of {item['host']}")


def verdicts(summary):
    sizes = {str(s["drawers"]): climb.verdict(s["drawers"], s) for s in summary if s["arm"] == "new"}
    return dict(sizes, both=set(sizes) == {"16", "64"} and all(v["all_met"] for v in sizes.values()))


def choose(resume):
    seeds = settings["choose"]
    found = counts("choose", {n: seeds for n in sorted(report)}, settings["waits"], grid)
    choice = best(found, grid, settings["waits"])
    climb.write("choose-counts.csv", count_rows(found, settings["waits"], {r: r for r in grid}))
    summary = learn("choose", {n: seeds for n in sorted(report)}, choice["winner"], None, resume)[1]
    climb.write("choose.csv", summary)
    save(selection, dict(code=climb.code, seeds=seeds, **choice))


def learn(phase, sizes, rule, found, resume):
    rows, summary = [], []
    for n, seeds in sizes.items():
        jobs = comparisons(n, rule)
        if found is None:
            jobs = {k: jobs[k] for k in ("new", "wait")}
        runs = [climb.batch(phase, n, s, jobs, resume) for s in seeds]
        for s, run in zip(seeds, runs) if found else ():
            data = subprocess.check_output([e2["exe"], "--generate", str(n), "4", str(s), str(65536*n)])
            same_masks(n, data, found[n, s], arms(rule), run)
        for name in jobs:
            group = [climb.row(n, s, name, run[name]) for s, run in zip(seeds, runs)]
            rows += group
            summary.append(climb.summarise(group))
    return rows, summary


def tables(rule, resume):
    names = arms(rule)
    rules = list(dict.fromkeys(names.values()))
    found = counts("report", report | count, [wait], rules)
    climb.write("counts.csv", count_rows(found, [wait], names))
    rows, summary = learn("report", report, rule, found, resume)
    climb.write("seeds.csv", rows)
    climb.write("table.csv", summary)
    save(root / "verdict.json", verdicts(summary))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=["choose", "report"], required=True)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    check_seeds(settings["choose"], report, count)
    inputs = ["lib", "bin/e2.ml", "bin/e2_recovery.ml", "bin/e2_grouping.ml", "bin/dune",
              "dune-project", "runs/e2/study.py", "runs/e2/settings.json", "runs/e1-items/table.py",
              "runs/e2-supplied/study.py", "runs/e2-recovery/study.py", "runs/e2-recovery/settings.json",
              "runs/e2-climb/study.py", "runs/e2-climb/settings.json", "runs/e2-climb/selection.json",
              "reference/expected.txt",
              *(str(root / p) for p in ("study.py", "settings.json", "regenerate.sh"))]
    if git("status", "--porcelain", "--", *inputs):
        parser.error("commit inputs first")
    climb.commit = git("rev-parse", "HEAD")
    climb.compiler = subprocess.check_output(["ocamlc", "-version"], text=True).strip()
    climb.code = digest([git("ls-tree", "-r", "HEAD", "--", *inputs), climb.compiler])
    if args.phase == "report":
        choice = json.loads(selection.read_text())
        clean = not git("status", "--porcelain", "--", str(selection))
        climb.recovery["committed"](choice, climb.code, clean)
        tables(choice["winner"], args.resume)
    else:
        choose(args.resume)
