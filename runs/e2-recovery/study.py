"""E2 at 64 drawers. Read structured settings, E2 pins, JSON and packed pairs.
In an exclusive checkout write fixed paths in runs/e2-recovery only. Create
missing directories and files, accept real directories and replace single-link
regular files. Refuse links, FIFOs, devices and other kinds. No path arguments
or descriptor paths. Keep inputs and records unedited. Resume regenerates streams
and repeats incomplete or mismatched jobs. Read tables only after full success.
"""
import argparse
import csv
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction
import hashlib
import json
import platform
from pathlib import Path
import resource
import runpy
from statistics import mean
import subprocess

supplied = runpy.run_path("runs/e2-supplied/study.py")
e2 = supplied["e2"]
directory, save, git, digest = (e2[k] for k in ("directory", "save", "git", "digest"))
root = directory(Path("runs/e2-recovery"))
settings = json.loads((root / "settings.json").read_text())
selection = root / "selection.json"
steps = 65536*64
exe = "_build/default/bin/e2_recovery.exe"
kinds = supplied["kinds"]
pin = Fraction(e2["pins"]()[64])


def check_seeds(choose, report):
    if list(choose) != [20031, 20032, 20033] or list(report) != list(range(20051, 20056)):
        raise ValueError("MISMATCH seed separation")


def model(fit="step", value=0, project=False, teacher="observed", delay=0, threshold=0):
    return [exe, fit, str(value), str(project).lower(), teacher, str(delay), str(threshold)]


def old(seed, arm, step):
    return [e2["exe"], "--supplied", "64", str(seed), str(steps), arm, str(step)]


def anchor(seed, name, sha, block):
    folder = supplied["root"] / "choose" / f"64-{seed}"
    arm = "pair" if name == "pair" else "shared"
    record = json.loads((folder / f"{arm}-0.1.json").read_text())
    # Pair's recorded digest covers sixteen budgets.
    if ((arm == "shared" and sha != record["sha256"])
            or block != record["result"]["blocks"][0]):
        raise ValueError("MISMATCH " + arm + " anchor")


def batch(phase, seed, jobs, resume):
    folder = directory(directory(root / phase) / str(seed))
    generate = [e2["exe"], "--generate", "64", "4", str(seed), str(steps)]
    before = resource.getrusage(resource.RUSAGE_CHILDREN).ru_utime
    data = subprocess.check_output(generate)
    seconds = resource.getrusage(resource.RUSAGE_CHILDREN).ru_utime - before
    sha = hashlib.sha256(data).hexdigest()
    if len(data) != steps+1:
        raise ValueError("MISMATCH length")
    stream = dict(command=generate, sha256=sha, code=code, host=e2["host_id"],
                  system=platform.system(), machine=platform.machine(),
                  ocaml=compiler, precision="float64")
    key = digest(stream)
    path = folder / "stream.json"
    if not resume or not e2["reusable"](path, key):
        save(path, dict(commit=commit, inputs=key, checksum=e2["checksum"](stream),
                        result=dict(stream, processor_seconds=seconds)))

    def run(job):
        name, command = job
        path = folder / (name+".json")
        inputs = digest([key, command])
        result = e2["reusable"](path, inputs) if resume else None
        if result is None:
            result = json.loads(subprocess.check_output(command, input=data))
            if result["stream_digest"] != hashlib.md5(data).hexdigest():
                raise ValueError("MISMATCH stream digest")
            save(path, dict(commit=commit, command=command, inputs=inputs, sha256=sha,
                            checksum=e2["checksum"](result), result=result))
        print(seed, name, result["processor_seconds"], result["failed"], flush=True)
        if result["failed"] is not None:
            if phase == "report":
                return name, result
            if name in ("plain", "pair"):
                raise ValueError("MISMATCH incomplete comparison")
            return name, None
        b, = result["blocks"]
        supplied["validate"](64, name, b)
        if phase == "choose" and name in ("plain", "pair"):
            anchor(seed, name, sha, b)
        return name, result

    with ThreadPoolExecutor(max_workers=2) as pool:
        return dict(pool.map(run, jobs.items()))


def best(grid, runs):
    scores = {}
    for name in grid:
        values = [r[name] for r in runs]
        scores[name] = mean(v["blocks"][0]["selection"] for v in values) if all(values) else None
    eligible = [k for k in scores if scores[k] is not None]
    if not eligible:
        raise ValueError("MISMATCH no complete setting")
    winner = min(eligible, key=scores.get)
    return dict(scores=scores, winner=winner, parameters=grid[winner])


def choose(pilot, resume):
    seeds = settings["choose"]
    fits = {f"fit-{c}-{int(p)}": (c, p) for p in settings["project"] for c in settings["c"]}
    constants = {f"constant-{a}": a for a in settings["constant"]}
    runs = []
    for seed in seeds:
        jobs = dict(plain=model(), pair=old(seed, "pair", 0.1))
        jobs.update({k: model("squares", *v) for k, v in fits.items()})
        jobs.update({k: model("constant", v) for k, v in constants.items()})
        runs.append(batch("choose", seed, jobs, resume))
        if pilot:
            return
    fit, constant = best(fits, runs), best(constants, runs)
    groups = {f"group-{d}-{t}": (d, t) for d in settings["prefix_denominator"]
              for t in settings["threshold"]}
    jobs = {k: model("squares", *fit["parameters"], delay=d, threshold=t)
            for k, (d, t) in groups.items()}
    group = best(groups, [batch("choose", s, jobs, resume) for s in seeds])
    save(selection, dict(code=code, seeds=seeds, fit=fit, constant=constant, group=group))


def committed(choice, code, clean):
    if not clean or choice["code"] != code:
        raise ValueError("MISMATCH commit matching choices before reporting")


def used(files, programs):
    """The names of all modules that the programs refer to, through other modules too. Every
    source opens Deep_schema. A module named as Deep_schema.Growth would not be seen."""
    refers = {}
    for line in subprocess.check_output(["ocamldep", "-modules", *files], text=True).splitlines():
        path, _, names = line.partition(":")
        refers.setdefault(path if path in programs else module(path), set()).update(names.split())
    found, todo = set(), list(programs)
    while todo:
        new = refers.get(todo.pop(), set()) - found
        found |= new
        todo += new
    return found


def module(path):
    return Path(path).stem.capitalize()


def saved(selection, inputs, compiler):
    """The committed choice, unless an input changed since the code that made it. A module of
    lib/ counts only if a program of the study uses it. The choice holds one digest over all of
    that code, so look for a commit that has it. Neither the commit that brought the choice nor
    a record beside it need have that code, since each can come after a later change."""
    if git("status", "--porcelain", "--", str(selection)):
        raise ValueError("MISMATCH commit the choice before reporting")
    choice = json.loads(selection.read_text())
    # Without --full-history git leaves out a branch whose changes a merge did not keep.
    for made in git("rev-list", "--full-history", "HEAD", "--", *inputs).split():
        before = git("ls-tree", "-r", made, "--", *inputs)
        if digest([before, compiler]) == choice["code"]:
            break
    else:
        raise ValueError("MISMATCH no commit has the code of the choice, with this compiler")
    now = git("ls-tree", "-r", "HEAD", "--", *inputs)
    old, new = (dict(line.split("\t")[::-1] for line in tree.splitlines()) for tree in (before, now))
    sources = [p for p in new if p.startswith(("lib/", "bin/")) and p.endswith((".ml", ".mli"))]
    needed = used(sources, [p for p in sources if p.startswith("bin/")])
    changed = [p for p in sorted(old.keys() | new.keys()) if old.get(p) != new.get(p)
               and not (p.startswith("lib/") and p.endswith((".ml", ".mli")) and module(p) not in needed)]
    if changed:
        raise ValueError(f"MISMATCH choice from the code at {made}, since when these changed: " + " ".join(changed))
    return choice


def comparisons(seed, choice):
    fit = choice["fit"]["parameters"]
    delay, threshold = choice["group"]["parameters"]
    jobs = dict(pair=old(seed, "pair", 0.1), shared=old(seed, "shared", 0.1),
                idle=old(seed, "idle", 0.2), key=model("squares", *fit),
                delayed=model("squares", *fit, delay=delay),
                learned=model("squares", *fit, delay=delay, threshold=threshold),
                constant=model("constant", choice["constant"]["parameters"]))
    for teacher in ("target", "input"):
        jobs["step-"+teacher] = model(teacher=teacher)
        jobs["key-"+teacher] = model("squares", *fit, teacher=teacher)
    return jobs


def row(seed, name, r, idle):
    out = dict(seed=seed, arm=name, failed_at=r["failed"])
    if r["failed"] is not None:
        return out
    b, = r["blocks"]
    out.update(D=b["D"], coin=b["coin"])
    for k in kinds:
        out[k] = b[k]["head"]
        out[k+"_item"] = b[k]["item"]
        out[k+"_variance"] = b[k]["idle"]["variance"]
    if idle is not None and idle != 0.0820:
        out["gap_closed"] = (0.0820-out["sticking"])/(0.0820-idle)
    out["below_cutoff"] = int(out["sticking"] < settings["sticking_cutoff"])
    out["below_pin"] = int(out["D"] < pin)
    for label, (_, error) in zip(("first", "quarter", "one", "later"), b["gaps"][1:], strict=True):
        out[label] = error
    for k in kinds:
        items = [v for v in r.get("items", []) if v["kind"] == k]
        for label, op in (("hit", set.intersection), ("miss", set.difference),
                          ("false", lambda a, b: b-a)):
            out[k+"_"+label] = (sum(len(op(set(v["true"]), set(v["selected"])))
                                    for v in items) if items else None)
    if "grid" in r:
        arrival = None
        for at, d in r["grid"]:
            arrival = (arrival or at) if d < pin else None
        out["arrival"] = arrival
    return out


def write(name, rows):
    with e2["output"](root / name) as f:
        fields = dict.fromkeys(k for row in rows for k in row)
        writer = csv.DictWriter(f, fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def tables(runs):
    rows, summary = [], []
    for name in runs[0][1]:
        group = []
        for seed, results in runs:
            r = results[name]
            idle = results["idle"]["blocks"]
            line = row(seed, name, r, idle[0]["sticking"]["head"] if idle else None)
            if r["failed"] is None and results["key"]["blocks"]:
                base = results["key"]["blocks"][0]
                for k in ("D", *kinds):
                    line[k+"_minus_key"] = line[k] - (base[k] if k == "D" else base[k]["head"])
            group.append(line)
            rows.append(line)
        failed = sum(g["failed_at"] is not None for g in group)
        avg = dict(arm=name, failed=failed)
        # A survivor mean could make an unstable update look successful.
        if not failed:
            for k in group[0]:
                if k not in ("arm", "seed", "failed_at", "arrival"):
                    values = [g.get(k) for g in group]
                    avg[k] = None if None in values else mean(values)
            for k in ("D", *kinds):
                avg[k+"_min"] = min(g[k] for g in group)
                avg[k+"_max"] = max(g[k] for g in group)
            if "arrival" in group[0]:
                avg["arrivals"] = sum(g["arrival"] is not None for g in group)
        summary.append(avg)
    write("seeds.csv", rows)
    write("table.csv", summary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=["pilot", "choose", "report"], required=True)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    check_seeds(settings["choose"], settings["report"])
    inputs = ["lib", "bin/e2.ml", "bin/e2_recovery.ml", "bin/dune", "dune-project",
              "runs/e2/study.py", "runs/e2/settings.json", "runs/e1-items/table.py",
              "runs/e2-supplied/study.py", "reference/expected.txt",
              *(str(root / p) for p in ("study.py", "settings.json", "regenerate.sh"))]
    if git("status", "--porcelain", "--", *inputs):
        parser.error("commit inputs first")
    commit = git("rev-parse", "HEAD")
    compiler = subprocess.check_output(["ocamlc", "-version"], text=True).strip()
    code = digest([git("ls-tree", "-r", "HEAD", "--", *inputs), compiler])
    if args.phase == "report":
        choice = saved(selection, inputs, compiler)
        tables([(s, batch("report", s, comparisons(s, choice), args.resume))
                for s in settings["report"]])
    else:
        choose(args.phase == "pilot", args.resume)
