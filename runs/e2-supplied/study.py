"""Supplied items, E2 development only. Read structured E2 settings, JSON
records, packed pairs and driver JSON. No path arguments. In an exclusive
checkout write only fixed paths in runs/e2-supplied. Create absent directories
and files, accept real directories, replace only single-link regular files.
Refuse links, FIFOs, devices, descriptor paths and other kinds.

Resume with unedited inputs. Regenerate streams and repeat incomplete or
mismatched jobs. Use summaries only after a complete successful series.
"""
import argparse
import hashlib
import json
import math
import platform
import resource
import runpy
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import mean

e2 = runpy.run_path("runs/e2/study.py")
directory, save, git = (e2[k] for k in ("directory", "save", "git"))
root = directory(Path("runs/e2-supplied"))
exe = e2["exe"]
choose = (20031, 20032, 20033)
report = (20041, 20042, 20043, 20044, 20045)
grid = (0.003, 0.01, 0.03, 0.06, 0.1, 0.15, 0.2, 0.3)
horizons = dict(pair=(1, 4, 16), thin=(4,), shared=(1,), idle=(1,), touch=(1,))
kinds = ("convention", "sticking")


def frozen(n):
    return e2["config"]["selected"][str(n)]["item"]


def validate(n, arm, block):
    steps = block["steps"]
    c, s = (block[k] for k in kinds)
    weighted = (2*c["head"] + s["head"] + block["coin"]) / 4
    if (not math.isclose(weighted, block["D"], abs_tol=1e-12)
            or block["samples"] != (steps//2 + 99)//100
            or sum(count for count, _ in block["gaps"]) != 10000*n//4):
        raise ValueError("MISMATCH scoring")
    if arm == "exact" and max(c["item"], s["item"]) > 1e-24:
        raise ValueError("MISMATCH exact filter")


def anchor(n, data, b):
    folder = e2["root"] / "development" / f"{n}-4-20031"
    old = json.loads(next(folder.glob("q1-supplied-*.json")).read_text())["result"]
    if (data[:b["steps"]+1] != (folder / "stream.pairs").read_bytes()
            or b["selection"] != old["selection"] or b["D"] != old["final"][1]):
        raise ValueError("MISMATCH development anchor")


def batch(n, seed, jobs, phase, resume, pool):
    folder = directory(directory(root / phase) / f"{n}-{seed}")
    unit = 65536*n
    generate = [exe, "--generate", str(n), "4", str(seed), str(unit*max(jobs.values()))]
    before = resource.getrusage(resource.RUSAGE_CHILDREN).ru_utime
    data = subprocess.check_output(generate)
    seconds = resource.getrusage(resource.RUSAGE_CHILDREN).ru_utime - before
    if len(data) != int(generate[-1])+1:
        raise ValueError("MISMATCH stream length")
    stream = dict(command=generate, sha256=hashlib.sha256(data).hexdigest(), code=code,
                  machine=platform.machine(), system=platform.system(),
                  host=e2["host_id"], precision="float64")
    meta = folder / "stream.json"
    key = e2["digest"](stream)
    if not resume or not e2["reusable"](meta, key):
        save(meta, dict(commit=commit, inputs=key, result=dict(stream, processor_seconds=seconds),
                        checksum=e2["checksum"](stream)))

    def run(spec):
        arm, step = spec
        length = unit*jobs[spec]
        prefix = data[:length+1]
        command = list(map(str, [exe, "--supplied", n, seed, length, arm, step]))
        path = folder / f"{arm}-{step}.json"
        sha = hashlib.sha256(prefix).hexdigest()
        inputs = e2["digest"]([key, command, sha])
        result = e2["reusable"](path, inputs) if resume else None
        if result is None:
            result = json.loads(subprocess.check_output(command, input=prefix))
            if result["stream_digest"] != hashlib.md5(prefix).hexdigest():
                raise ValueError("MISMATCH stream digest")
            save(path, dict(commit=commit, command=command, inputs=inputs, sha256=sha,
                            checksum=e2["checksum"](result), result=result))
        blocks = {b["steps"]//unit: b for b in result["blocks"]}
        for b in blocks.values():
            validate(n, arm, b)
        if seed == 20031 and spec == ("pair", frozen(n)):
            anchor(n, data, blocks[1])
        print(n, seed, arm, step, result["processor_seconds"], result["failed"], flush=True)
        return spec, result

    return dict(pool.map(run, jobs))


def block(result, n, m):
    return next((b for b in result["blocks"] if b["steps"] == m*n*65536), None)


def select(n, runs):
    choices = {}
    for arm, multiples in horizons.items():
        for m in multiples:
            scores = {}
            for step in grid:
                blocks = [block(r[arm, step], n, m) for r in runs]
                scores[step] = (mean(b["selection"] for b in blocks) if all(blocks) else None)
            try:
                step = e2["bracket"](grid, scores)
                bracketed = True
            except ValueError:
                step, bracketed = frozen(n), False
            choices[arm, m] = dict(arm=arm, multiple=m, scores=scores, bracketed=bracketed,
                                   step=step)
    return choices


def comparisons(n, choices):
    for (arm, m), entry in choices.items():
        yield arm, m, entry["step"]
    for m in horizons["pair"]:
        yield "pair", m, frozen(n)
    yield "thin", 4, choices["pair", 4]["step"]
    yield "thin", 4, frozen(n)
    yield "start", 1, frozen(n)
    yield "exact", 1, 0


def check_replay(record, result):
    result["host_id"] = record["result"]["host_id"]
    if e2["checksum"](result) != record["checksum"]:
        raise ValueError("MISMATCH replay")


def check_command(record, command, compiler):
    if record["command"] != command:
        raise ValueError("MISMATCH replay command")
    required = record["result"]["ocaml"]
    if required != compiler:
        raise ValueError(f"MISMATCH replay needs OCaml {required}, found {compiler}")


def replay_jobs(items, compiler):
    pins = e2["pins"]()
    for n in e2["sizes"]:
        choice = e2["config"]["selected"][str(n)]
        for g in ([4] if n == 16 else e2["config"]["groups"]):
            folder = e2["root"] / "confirmation" / f"{n}-{g}-20101"
            for q, src, mode, cap, h, i, step in e2["arms"](n, g, choice):
                if (items or n == 64) and src in ("oracle", "traces", *e2["cells"]):
                    continue
                path = folder / f"{q}-{src}-{mode}-{h}-{i}-{step}.json"
                command = list(map(str, [exe, n, g, 20101, n*65536, src, mode, cap,
                                         h, i, step, pins[n]]))
                record = json.loads(path.read_text())
                check_command(record, command, compiler)
                yield path, command, record


def replay(items, pool):
    def check(job):
        path, command, record = job
        result = json.loads(subprocess.check_output(command,
                            input=(path.parent / "stream.pairs").read_bytes()))
        check_replay(record, result)
        print(path, result["processor_seconds"], flush=True)

    # Check the whole inventory before paying for even the first learner.
    compiler = subprocess.check_output(["ocamlc", "-version"], text=True).strip()
    jobs = list(replay_jobs(items, compiler))
    list(pool.map(check, jobs))


def check_seeds(choose, report):
    if set(report) & set(choose) or any(20101 <= s <= 20130 for s in (*choose, *report)):
        raise ValueError("MISMATCH seed separation")


def study(args, pool):
    if args.phase in ("replay", "items"):
        return replay(args.phase == "items", pool)
    check_seeds(choose, report)
    choices = {}
    for n in e2["sizes"]:
        if args.phase == "pilot":
            batch(n, choose[0], {("pair", frozen(n)): 1}, "pilot", args.resume, pool)
            continue
        jobs = {(arm, step): max(ms) for arm, ms in horizons.items() for step in grid}
        runs = [batch(n, seed, jobs, "choose", args.resume, pool) for seed in choose]
        choices[n] = select(n, runs)
        save(root / f"selection-{n}.json", dict(seeds=choose, choices=list(choices[n].values())))
    if args.phase != "all":
        return
    for n in e2["sizes"]:
        specs = list(dict.fromkeys(comparisons(n, choices[n])))
        jobs = {}
        for arm, m, step in specs:
            jobs[arm, step] = max(m, jobs.get((arm, step), 0))
        for seed in report:
            runs = batch(n, seed, jobs, "report", args.resume, pool)
            if any(r["failed"] is not None for r in runs.values()):
                raise ValueError("MISMATCH incomplete reporting run")
    runpy.run_path(str(root / "tables.py"), run_name="__main__")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", default="all", choices=["pilot", "choose", "all", "replay", "items"])
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    inputs = ["lib", "bin/e2.ml", "bin/dune", "dune-project", "runs/e2/study.py",
              "runs/e2/settings.json", "runs/e1-items/table.py", str(root / "study.py"),
              str(root / "regenerate.sh")]
    if git("status", "--porcelain", "--", *inputs):
        parser.error("commit inputs first")
    commit = git("rev-parse", "HEAD")
    code = e2["digest"]([git("ls-tree", "-r", "HEAD", "--", *inputs),
                         subprocess.check_output(["ocamlc", "-version"], text=True)])
    with ThreadPoolExecutor(max_workers=2) as pool:
        study(args, pool)
