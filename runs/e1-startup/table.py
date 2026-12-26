"""Paired E1 creation study in an exclusive checkout. Read structured driver
JSON, settings and, only with --resume, our own completed seed records.
Fixed paths below runs/e1-startup only. Create absent directories or use
real directories. Create absent files or replace single-link regular files.
Reject symlinks, hard links, FIFOs, devices and all other kinds. No path
arguments or descriptor paths. No concurrent writers or external edits.

After interruption rerun with --resume on the same clean code revision.
Reuse only complete seed records with matching commit, settings and job.
Recompute interrupted seeds and rebuild tables after all seeds finish.
Without --resume run every seed again.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from math import sqrt
from pathlib import Path
import runpy
import shlex
import stat
from statistics import mean, quantiles, stdev
import subprocess


writers = runpy.run_path("runs/e1-items/table.py")
directory, output = writers["directory"], writers["output"]
root = directory(directory(Path("runs")) / "e1-startup")
settings = (root / "settings.json").read_bytes()
design = json.loads(settings)
worlds = ("flip", "float-reset")
protocols = design["protocols"]
names = [f"{p}/{s}" for p in protocols for s in design["shares"]]


def run(job):
    world, seed = job
    path = root / world / f"{seed}.json"
    cmd = [executable, "--startup", "--seed", str(seed)]
    if world == "flip":
        cmd.append("--flip")
    header = dict(commit=commit, settings_sha256=hashlib.sha256(settings).hexdigest(),
                  command=shlex.join(cmd), seed=seed, world=world.replace("-", "/"))
    if args.resume and (path.is_symlink() or path.exists()):
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError(path)
        try:
            saved = json.loads(path.read_text())
        except json.JSONDecodeError:
            pass  # interrupted write
        else:
            if header.items() <= saved.items() and list(saved["arms"]) == names:
                return saved
    r = json.loads(subprocess.check_output(cmd))
    if (r["seed"] != seed or r["world"] != header["world"] or r["steps"] != design["steps"]
            or [a["name"] for a in r["arms"]] != names):
        raise ValueError(f"unexpected design for {job}")
    arms = r.pop("arms")
    for a in arms:
        del a["wrong100"]
        a["blocks"] = {k: a["blocks"][k] for k in ("host", "mean")}
    r.update(header)
    with output(path) as f:
        f.write(json.dumps(r, allow_nan=False)[:-1] + ',\n"arms": {\n')
        r["arms"] = {a.pop("name"): a for a in arms}
        f.write(",\n".join(json.dumps(k) + ":" + json.dumps(v, allow_nan=False, separators=(",", ":"))
                           for k, v in r["arms"].items()))
        f.write("\n}}\n")
    print(world, seed, r["processor_seconds"], flush=True)
    return r


def redundant(event):
    return event["kind"] != "independent"


def paths(a):
    return {e["path"] for e in a["events"] if redundant(e)}


def difference(xs):
    if not xs:
        return "—"
    se = f"{stdev(xs)/sqrt(len(xs)):.2f}" if len(xs) > 1 else "—"
    return f"{mean(xs):+.2f}±{se}"


def summary(group, base):
    events = [e for a in group for e in a["events"]]
    red = [e for e in events if redundant(e)]
    remaining = [c for a in group for c in a["candidates"] if redundant(c)]
    ts = [a["T"] for a in group if a["T"] is not None]
    quartiles = quantiles(ts, n=4, method="inclusive") if len(ts) > 1 else ts
    pairs = list(zip(group, base, strict=True))
    dt = [a["T"] - b["T"] for a, b in pairs if None not in (a["T"], b["T"])]
    dr = [len(paths(a)) - len(paths(b)) for a, b in pairs]
    scores = [a["half"]["host"] for a in group]
    return [
        len(events) - len(red), len(red), sum(len(e["path"]) >= 3 for e in red),
        sum(e["requests"] > 1 for e in red),
        sum(c["support"] < 512 for c in remaining),
        sum(c["support"] == 512 and not c["passes"] for c in remaining),
        len(ts), "/".join(f"{q:g}" for q in quartiles) or "—",
        len(dt), difference(dt), difference(dr),
        sum(len(paths(b) - paths(a)) for a, b in pairs),
        sum(len(paths(a) - paths(b)) for a, b in pairs),
        f"{mean(e['since_change'] for e in events):.1f}" if events else "—",
        f"{mean(a['test_updates'] for a in group):.1f}",
        f"{mean(a['test_fits'] for a in group):.1f}",
        f"{mean(scores):.8f}"
    ]


def table(runs):
    lines = ["Paired differences from frozen, mean ± SE per seed. ΔT on joint arrivals.",
             "arm useful redundant long multi short failing arrivals Q1/T/Q3 joint ΔT ΔR "
             "lost gained winner_matches matches fits D"]
    for share in design["shares"]:
        rows = [{p: r["arms"][f"{p}/{share}"] for p in protocols} for r in runs]
        # A truncated trajectory cannot earn credit for avoiding creation.
        complete = [row for row in rows if all(a["failed"] is None for a in row.values())]
        failures = {p: sum(row[p]["failed"] is not None for row in rows) for p in protocols}
        lines.append(f"Share {share}, complete seeds {len(complete)}/{len(rows)}, failures "
                     + (", ".join(f"{p} {n}" for p, n in failures.items() if n) or "none"))
        if not complete:
            continue
        groups = {p: [row[p] for row in complete] for p in protocols}
        base = groups["share"]
        for p, group in groups.items():
            lines.append(" ".join(map(str, [f"{p}/{share}", *summary(group, base)])))
        for w in (128, 512):
            f, l, d = [[len(paths(a)) for a in groups[p]]
                       for p in ("share", f"delayed{w}", f"discard{w}")]
            wait = [x-y for x, y in zip(f, l, strict=True)]
            start = [x-y for x, y in zip(l, d, strict=True)]
            lines.append(f"  w={w} frozen {sum(f)} = wait {sum(wait)} ({difference(wait)})"
                         f" + start-up {sum(start)} ({difference(start)}) + competition {sum(d)}")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    subprocess.run(["git", "diff", "--exit-code", "--quiet", "HEAD", "--", "lib", "bin/e1_chain.ml",
                    "bin/dune", "dune-project", "runs/e1-items/table.py", "runs/e1-startup/settings.json",
                    "runs/e1-startup/table.py", "runs/e1-startup/regenerate.sh"], check=True)
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    # Resolve the active build directory once, before parallel workers start.
    executable = os.path.relpath(subprocess.check_output(
        ["dune", "exec", "--no-build", "bin/e1_chain.exe", "--", "--print-path"],
        text=True).rstrip("\n"))
    for world in worlds:
        directory(root / world)
    first, last = design["confirmation"]
    with ThreadPoolExecutor(2) as pool:
        for phase, seeds in (("development", design["development"]),
                             ("confirmation", range(first, last + 1))):
            for world in worlds:
                runs = list(pool.map(run, [(world, s) for s in seeds]))
                with output(root / f"{world}-{phase}.txt") as f:
                    f.write(table(runs))
