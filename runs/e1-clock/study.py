"""The clock of the carried fits on E1's streams. Read structured settings, driver JSON and the
records of runs/e1-startup. In an exclusive checkout write fixed paths in runs/e1-clock only.
Create missing directories and files, accept real directories and replace single-link regular
files. Refuse links, FIFOs, devices and other kinds. No path arguments or descriptor paths.

Each record names the checksum of the program that made it. With --resume a record is kept if
the program and its command are the same. Read tables only after full success.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import runpy
from statistics import mean, median
import subprocess

startup = runpy.run_path("runs/e1-startup/table.py")
e2 = runpy.run_path("runs/e2/study.py")
output, directory, redundant, difference = (startup[k] for k in ("output", "directory", "redundant", "difference"))
save, git, digest = (e2[k] for k in ("save", "git", "digest"))
root = directory(Path("runs/e1-clock"))
settings = json.loads((root / "settings.json").read_text())
exe = "_build/default/bin/e1_chain.exe"
worlds = ("flip", "float-reset")
names = [f"{p}/{s}" for p in settings["protocols"] for s in settings["shares"]]


def arm(a):
    """What is kept of an arm, in the form of runs/e1-startup."""
    a = {k: v for k, v in a.items() if k != "wrong100"}
    return dict(a, blocks={k: a["blocks"][k] for k in ("host", "mean")})


def designed(seed, r):
    """A record, new or kept, is of the design in settings.json."""
    if r["seed"] != seed or r["steps"] != settings["steps"] or list(r["arms"]) != names:
        raise ValueError(f"MISMATCH design of seed {seed}")


def repeats(world, seed, arms):
    """The two older rules must give their records again."""
    old = json.loads(Path(f"runs/e1-startup/{world}/{seed}.json").read_text())["arms"]
    for name in arms:
        if name in old and dict(arms[name]) != {**old[name], "name": name}:
            raise ValueError(f"MISMATCH record of {name} on {world} {seed}")


def paired(arms):
    """The two carried clocks agree until the first creation, which includes its evidence."""
    for share in settings["shares"]:
        a, b = (arms[f"{p}/{share}"] for p in ("carry128", "restart128"))
        if a["failed"] is not None or b["failed"] is not None:
            continue
        if a["events"][:1] != b["events"][:1]:
            raise ValueError("MISMATCH first creation")
        whole = a["events"][0]["at"] // 1000 if a["events"] else None
        if any(a["blocks"][k][:whole] != b["blocks"][k][:whole] for k in a["blocks"]):
            raise ValueError("MISMATCH early change")


def run(job):
    world, seed = job
    path = root / world / f"{seed}.json"
    command = [exe, "--clock", "--seed", str(seed), *(["--flip"] if world == "flip" else [])]
    key = digest([program, command])
    r = e2["reusable"](path, key) if args.resume else None
    if r is None:
        r = json.loads(subprocess.check_output(command))
        r["arms"] = {a["name"]: arm(a) for a in r["arms"]}
        designed(seed, r)
        save(path, dict(commit=commit, program=program, command=command, inputs=key, checksum=e2["checksum"](r), result=r))
    designed(seed, r)
    if seed <= settings["hint"][1]:
        repeats(world, seed, r["arms"])
    paired(r["arms"])
    print(world, seed, r["processor_seconds"], flush=True)
    return r


def table(title, runs):
    lines = [title, "Δ is restart less carry, mean ± SE per seed. ΔT is over joint arrivals.",
             "arm useful redundant arrivals median_T winner_matches fits D"]
    for share in settings["shares"]:
        rows = {p: [r["arms"][f"{p}/{share}"] for r in runs] for p in settings["protocols"]}
        # A run that broke off cannot earn credit for creating less.
        good = [i for i in range(len(runs)) if all(group[i]["failed"] is None for group in rows.values())]
        rows = {p: [group[i] for i in good] for p, group in rows.items()}
        lines.append(f"Share {share}, complete seeds {len(good)}/{len(runs)}")
        if not good:
            continue
        for p, group in rows.items():
            events = [e for a in group for e in a["events"]]
            times = [a["T"] for a in group if a["T"] is not None]
            red = sum(map(redundant, events))
            since = [e["since_change"] for e in events]
            lines.append(" ".join(map(str, [
                f"{p}/{share}", len(events)-red, red, len(times), f"{median(times):g}" if times else "—",
                f"{mean(since):.1f}" if since else "—", f"{mean(a['test_fits'] for a in group):.1f}",
                f"{mean(a['half']['host'] for a in group):.8f}"])))
        pairs = list(zip(rows["carry128"], rows["restart128"], strict=True))
        count = [[sum(map(redundant, a["events"])) for a in pair] for pair in pairs]
        useful = [[sum(not redundant(e) for e in a["events"]) for a in pair] for pair in pairs]
        dt = [b["T"]-a["T"] for a, b in pairs if None not in (a["T"], b["T"])]
        lines.append(f"  Δ redundant {difference([b-a for a, b in count])}, on {sum(b < a for a, b in count)} seeds fewer and "
                     f"{sum(b > a for a, b in count)} more. Δ useful {difference([b-a for a, b in useful])}. ΔT {difference(dt)} on {len(dt)}")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    inputs = ["lib", "bin/e1_chain.ml", "bin/dune", "dune-project", "runs/e1-items/table.py", "runs/e1-startup/table.py",
              "runs/e1-startup/settings.json", "runs/e2/study.py", "runs/e2/settings.json", "reference/expected.txt",
              *(str(root / p) for p in ("study.py", "settings.json", "regenerate.sh"))]
    if git("status", "--porcelain", "--", *inputs):
        parser.error("commit inputs first")
    commit = git("rev-parse", "HEAD")
    program = hashlib.sha256(Path(exe).read_bytes()).hexdigest()
    for world in worlds:
        directory(root / world)
    with ThreadPoolExecutor(2) as pool:
        for part in ("development", "hint", "fresh"):
            first, last = settings[part]
            for world in worlds:
                runs = list(pool.map(run, [(world, seed) for seed in range(first, last+1)]))
                with output(root / f"{world}-{part}.txt") as f:
                    f.write(table(f"{world}, seeds {first} to {last}, {settings['steps']} steps.", runs))
