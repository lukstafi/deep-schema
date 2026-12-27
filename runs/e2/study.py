"""E2 in an exclusive checkout. Only structured settings, driver JSON,
packed streams and the two named workshop threshold pins are inputs.
Only fixed paths under runs/e2. Create missing directories, use existing
real ones, create absent files or replace single-link regular files. Refuse
links, FIFOs, devices and other kinds. No user paths or descriptor paths.

Resume regenerates the stream and reuses complete matching jobs only.
Keep records unedited. Interrupted writes are rerun. Use a summary only
after its whole phase has succeeded. A subset never publishes a full table.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from functools import partial
import hashlib
import json
from math import isfinite
from pathlib import Path
import platform
import resource
import runpy
from statistics import mean
import subprocess
import time

writers = runpy.run_path("runs/e1-items/table.py")
directory, output = writers["directory"], writers["output"]
root = directory(directory(Path("runs")) / "e2")
config = json.loads((root / "settings.json").read_text())
exe = "_build/default/bin/e2.exe"
cells = ("trace", "gru")
sizes = (16, 64)
# Keep personal machine names out of published records.
host_id = hashlib.sha256(platform.node().encode()).hexdigest()[:16]


def pins():
    names = {f"workshop.threshold.{n}.pinned": n for n in sizes}
    values = {}
    for line in Path("reference/expected.txt").read_text().splitlines():
        key, _, value = line.split("#")[0].partition("=")
        if key.strip() in names:
            n = names[key.strip()]
            if n in values:
                raise ValueError("duplicate threshold")
            values[n] = value.strip()
    if values.keys() != set(sizes):
        raise ValueError("missing threshold")
    return values


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def save(path, record):
    # Keep machine measurements on their own lines for the project diff.
    def render(value, indent):
        if not isinstance(value, dict):
            return json.dumps(value, allow_nan=False, separators=(",", ":"))
        pad = " " * indent
        fields = [f'{pad}  "{k}": {render(v, indent+2)}' for k, v in value.items()]
        return "{\n" + ",\n".join(fields) + "\n" + pad + "}"
    with output(path) as f:
        f.write(render(record, 0) + "\n")


def checksum(result):
    volatile = ("processor_seconds", "steps_per_second", "peak_heap_bytes")
    return digest({k: v for k, v in result.items() if k not in volatile})


def reusable(path, key):
    if path.is_symlink() or not path.is_file() or path.stat().st_nlink != 1:
        return None
    try:
        r = json.loads(path.read_text())
    except json.JSONDecodeError:
        return None
    if isinstance(r, dict) and r.get("inputs") == key and isinstance(r.get("result"), dict) and (
            r.get("checksum") == checksum(r["result"])):
        return r["result"]
    return None


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def job(stream, spec):
    q, source, mode, cap, head, item, step = spec
    n, group, seed, steps, data, folder = stream
    if (head not in ("visits", "global", "constant") or item not in ("visits", "global", "constant", "pair")
            or type(step) not in (int, float) or not isfinite(step) or step < 0):
        raise ValueError("invalid schedule")
    name = f"{q}-{source}-{mode}-{head}-{item}-{step}"
    path = folder / f"{name}.json"
    command = list(map(str, [exe, n, group, seed, steps, source, mode, cap, head, item, step, thresholds[n]]))
    key = digest([config["version"], code, host_id, command, hashlib.sha256(data).hexdigest(),
                  config["rule"] if args.phase == "confirmation" else None])
    result = reusable(path, key) if args.resume else None
    if result is None:
        result = json.loads(subprocess.check_output(command, input=data))
        result["host_id"] = host_id
        if result["stream_digest"] != hashlib.md5(data).hexdigest():
            raise ValueError("MISMATCH stream digest")
        if result["failed"] is None and result["selection_samples"] != (steps - steps//2 + 99)//100:
            raise ValueError("MISMATCH selection window")
        save(path, dict(command=command, commit=commit, inputs=key, code=code,
                        checksum=checksum(result), result=result))
    print(folder.name, name, result["processor_seconds"], result["selection"], flush=True)
    # The compact summary never needs checkpoint vectors after validation.
    result.pop("blocks")
    return (n, group, seed, *spec), result


def batch(phase, n, group, seed, steps, jobs):
    if (type(n) is not int or n not in sizes or type(group) is not int
            or group not in ((4,) if n == 16 else (2, 4, 8, 16)) or type(seed) is not int):
        raise ValueError("invalid layout or seed")
    folder = directory(directory(root / phase) / f"{n}-{group}-{seed}")
    command = list(map(str, [exe, "--generate", n, group, seed, steps]))
    start = time.process_time()
    before = resource.getrusage(resource.RUSAGE_CHILDREN).ru_utime
    data = subprocess.check_output(command)
    seconds = resource.getrusage(resource.RUSAGE_CHILDREN).ru_utime - before + time.process_time() - start
    if len(data) != steps + 1:
        raise ValueError("MISMATCH stream length")
    packed, meta = folder / "stream.pairs", folder / "stream.json"
    # Leave the original generator receipt intact when replay agrees.
    receipt = dict(command=command, code=code, host_id=host_id, sha256=hashlib.sha256(data).hexdigest(),
                   machine=platform.machine(), system=platform.system(), precision="float64")
    same = False
    if args.resume and all(not p.is_symlink() and p.is_file() and p.stat().st_nlink == 1
                           for p in (packed, meta)):
        try:
            previous = json.loads(meta.read_text())
            same = (isinstance(previous, dict) and all(previous.get(k) == v for k, v in receipt.items())
                    and "commit" in previous and "processor_seconds" in previous
                    and packed.read_bytes() == data)
        except json.JSONDecodeError:
            pass
    if not same:
        with output(packed) as f:
            f.buffer.write(data)
        save(meta, dict(receipt, commit=commit, processor_seconds=seconds))
    stream = n, group, seed, steps, data, folder
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        return list(pool.map(partial(job, stream), jobs))


def arms(n, group, choice):
    h, i = choice["schedule"]
    if group == 4:
        for src in ("oracle", "traces", "supplied", *cells):
            step = choice["item"] if src == "supplied" else choice.get(src, 0)
            yield "q1", src, "fixed", n//2, h, i, step
        for mode in ("parallel", "serial"):
            yield "q1", "residual", mode, n//2, h, i, choice["item"]
    for src in ("residual", "local", "exhausted", "random", "prune"):
        for mode in ("parallel", "serial"):
            yield "q2", src, mode, n//2 if src == "prune" else 2*n, h, i, choice["item"]


def pilot():
    for n in sizes:
        choice = dict(schedule=["visits", "visits"], item=0.1, trace=0.3, gru=1)
        rows = batch("pilot", n, 4, config["development"][0], 65536, arms(n, 4, choice))
        for q, copies in (("q1", 1), ("q2", 1 if n == 16 else 4)):
            cost = sum(r["processor_seconds"] for k, r in rows if k[3] == q)
            print("pilot projection", n, q, cost*n*copies*30/3600, "core hours", flush=True)


def average(rows):
    return None if any(r["failed"] is not None for r in rows) else mean(r["selection"] for r in rows)


def best(scores):
    valid = [s for s in scores if scores[s] is not None]
    if not valid:
        raise ValueError("MISMATCH no complete setting")
    return min(valid, key=scores.get)


def bracket(grid, scores):
    choice = best(scores)
    j = grid.index(choice)
    if j == 0 or j == len(grid)-1 or any(scores[t] is None or scores[t] <= scores[choice]
                                         for t in (grid[j-1], grid[j+1])):
        raise ValueError(f"MISMATCH unbracketed minimum at {choice}")
    return choice


def item_scores(grid, rows):
    # Both placements carry equal weight on each seed. Oracle beliefs
    # never depend on the item step and cannot establish a bracket.
    return {step: average([r for k, r in rows if k[4] in ("supplied", "late") and k[9] == step])
            for step in grid}


def tune():
    chosen = {}
    scores_by_size = {}
    for n in sizes:
        size = str(n)
        jobs = sorted({("schedule", src, "fixed", n//2, h, i if src != "oracle" else "visits",
                        0 if src == "oracle" else 0.1)
                       for h, i in config["schedules"] for src in ("oracle", "supplied", "late")})
        records = [row for seed in config["development"]
                   for row in batch("schedule", n, 4, seed, 65536*n, jobs)]
        scores = {}
        for h, i in config["schedules"]:
            matched = [r for k, r in records if k[7] == h and (k[4] == "oracle" or k[8] == i)]
            scores[h, i] = average(matched)
            print("schedule", n, h, i, scores[h, i], flush=True)
        scores_by_size[size] = dict(schedules=[[*key, v] for key, v in scores.items()])
        h, i = best(scores)
        if i == "constant":
            raise ValueError("fixed 0.005 has no adjustable initial step")
        grids = config["grid"][size]
        grid = grids["item"]
        # The schedule comparison already ran 0.1 on these full streams.
        matched = [(k, r) for k, r in records if k[7:9] == (h, i)]
        jobs = [("schedule", src, "fixed", n//2, h, i, step)
                for src in ("supplied", "late") for step in grid if step != 0.1]
        matched.extend(row for seed in config["development"]
                       for row in batch("schedule", n, 4, seed, 65536*n, jobs))
        scores = item_scores(grid, matched)
        print("bracket", n, "item", scores, flush=True)
        scores_by_size[size]["item"] = [[v, scores[v]] for v in grid]
        chosen[size] = dict(schedule=[h, i], item=bracket(grid, scores))
        if args.phase == "schedule":
            continue
        jobs = [("bracket", src, "fixed", n//2, h, i, step)
                for src in cells for step in grids[src]]
        records = [row for seed in config["development"]
                   for row in batch("bracket", n, 4, seed, config["prefix"][size], jobs)]
        for src in cells:
            grid = grids[src]
            scores = {v: average([r for k, r in records if k[4] == src and k[9] == v]) for v in grid}
            print("bracket", n, src, scores, flush=True)
            scores_by_size[size][src] = [[v, scores[v]] for v in grid]
            chosen[size][src] = bracket(grid, scores)
    save(root / ("schedule.json" if args.phase == "schedule" else "selection.json"),
         dict(scores=scores_by_size, selected=chosen))
    print("selected", json.dumps(chosen), flush=True)
    return chosen


def full(selected):
    from tables import summarize
    confirm = args.phase == "confirmation"
    start, stop = config["confirmation"]
    seeds = list(range(start, stop+1)) if confirm else config["full_development"]
    if args.seeds and not set(args.seeds) <= set(seeds):
        raise ValueError("seed outside phase")
    rows = []
    for seed in seeds:
        if args.seeds and seed not in args.seeds:
            continue
        for n in sizes:
            for group in ([4] if n == 16 else (config["groups"] if confirm else [2, 4, 8, 16])):
                jobs = [j for j in arms(n, group, selected[str(n)])
                        if not confirm or j[0] == "q1" or seed-start < config["q2_seeds"]]
                if jobs:
                    rows.extend(batch(args.phase, n, group, seed, n*65536, jobs))
    if not args.seeds:
        summarize(root / args.phase, output, rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", default="development",
                        choices=["pilot", "schedule", "bracket", "development", "confirmation"])
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=4)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--seeds", type=int, nargs="+")
    args = parser.parse_args()
    first, last = config["confirmation"]
    if set(config["development"]) & set(range(first, last+1)) or not (
            set(config["full_development"]) <= set(config["development"])):
        parser.error("development and confirmation must be disjoint")
    if args.phase == "confirmation" and not (config["rule"] and config["selected"]):
        parser.error("confirmation blocked pending the maintainer's rule")
    if args.seeds and args.phase not in ("development", "confirmation"):
        parser.error("subsets apply to full runs only")
    if git("status", "--porcelain", "--", "lib", "bin", "dune-project", "reference/expected.txt",
           "runs/e2/*.py", "runs/e2/*.sh", "runs/e2/settings.json"):
        parser.error("commit inputs first")
    commit = git("rev-parse", "HEAD")
    code = digest([git("ls-tree", "-r", "HEAD", "--", "lib", "bin/e2.ml", "bin/dune",
                       "dune-project", "runs/e2/study.py", "runs/e2/regenerate.sh"),
                   subprocess.check_output(["ocamlc", "-version"], text=True).strip()])
    thresholds = pins()
    if args.phase == "pilot":
        pilot()
    elif args.phase == "confirmation":
        full(config["selected"])
    else:
        selected = tune()
        if args.phase == "development":
            if config["selected"] and config["selected"] != selected:
                parser.error("development selection changed")
            full(selected)
