"""Run the fresh series: handed items, found items at two limits, two trained cells and exact
beliefs, at 16 and 64 drawers. This script only runs learners and saves what they print.
tables.py applies the rule of settings.json.

Read structured settings, the E2 pins, JSON records and packed pairs. In an exclusive checkout
write fixed paths in runs/e2-fresh only. Create missing directories and files, accept real
directories and replace single-link regular files. Refuse links, FIFOs, devices and other
kinds. No path arguments or descriptor paths. Keep inputs and records unedited.

Each record names the checksum of the program that made it, its command and its stream. A
record that matches all three is kept, whatever commit built the program and however many
processes ran. One cut short by an interruption runs again. In the series, a whole record that
does not match is refused and never overwritten. To repeat it, delete it.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import importlib.util
import json
from pathlib import Path
import platform
import subprocess

spec = importlib.util.spec_from_file_location("found", "runs/e2-found/study.py")
found = importlib.util.module_from_spec(spec)
spec.loader.exec_module(found)
e2 = found.e2
directory, save, git, digest, checksum = (e2[k] for k in ("directory", "save", "git", "digest", "checksum"))
root = directory(Path("runs/e2-fresh"))
settings = json.loads((root / "settings.json").read_text())
arms, sizes, cells = tuple(settings["arms"]), (16, 64), ("trace", "gru")
exe = Path(e2["exe"])
# Processor seconds of a run, only to start the long ones first.
seconds = {(64, "gru"): 3100, (64, "trace"): 930, (64, "found-wide"): 85, (64, "found-half"): 85, (16, "gru"): 54,
           (16, "trace"): 16, (64, "supplied"): 15, (64, "oracle"): 10}
inputs = ["lib", "bin/e2.ml", "bin/dune", "dune-project", "reference/expected.txt", "runs/e1-items/table.py",
          *(f"runs/{p}" for p in ("e2/study.py", "e2/tables.py", "e2/settings.json", "e2-supplied/study.py",
                                  "e2-recovery/study.py", "e2-recovery/settings.json", "e2-climb/study.py",
                                  "e2-climb/settings.json", "e2-climb/selection.json", "e2-grouping/selection.json",
                                  "e2-found/study.py", "e2-found/settings.json")),
          *(str(root / p) for p in ("settings.json", "study.py", "tables.py", "check.py", "regenerate.sh"))]


def seeds(phase):
    """The seeds of a phase. All others are spent or belong to a later study."""
    if settings["trial"] != [20031, 20032, 20033] or settings["series"] != [20201, 20230]:
        raise ValueError("MISMATCH seeds")
    first, last = settings["series"]
    return settings["trial"] if phase == "trial" else list(range(first, last+1))


def command(n, seed, arm, steps=None):
    return [str(exe), str(n), "4", str(seed), str(steps or 65536*n), *settings["commands"][str(n)][arm].split()]


def generator(n, seed):
    return [str(exe), "--generate", str(n), "4", str(seed), str(65536*n)]


def earlier(n, seed, arm):
    """The command as the studies before would write it from their own settings."""
    same = "heads=restart", "after=10"
    if arm == "supplied":
        return found.arm(n, seed, arm, n//2, *same)
    if arm in ("found-half", "found-wide"):
        return found.arm(n, seed, "residual-age", n//2 if arm == "found-half" else 2*n, "fits=restart", *same)
    first = e2["config"]["selected"][str(n)]
    return list(map(str, [exe, n, 4, seed, 65536*n, arm, "fixed", n//2, *first["schedule"], first.get(arm, 0), e2["pins"]()[n]]))


def check_commands():
    for n in sizes:
        for arm in arms:
            if command(n, 1, arm) != earlier(n, 1, arm):
                raise ValueError(f"MISMATCH command of {arm} at {n}")


def jobs(phase):
    """Every run of a phase as size, seed, arm and length, the longest first."""
    prefix = settings["trial_prefix"]
    out = [(n, seed, arm, prefix if phase == "trial" and n == 64 and arm in cells else 65536*n)
           for n in sizes for seed in seeds(phase) for arm in arms]
    if phase == "trial":
        out = [job for job in out if job[3] != prefix or job[1] == settings["trial"][0]]
    return sorted(out, key=lambda job: (-seconds.get((job[0], job[2]), 0), job))


def folder(phase, n, seed):
    return root / phase / f"{n}-{seed}"


def load(path):
    """A whole record, or None if there is none or an interruption cut it short."""
    if path.is_symlink() or (path.exists() and (not path.is_file() or path.stat().st_nlink != 1)):
        raise ValueError(f"MISMATCH kind of {path}")
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def matches(record, program, command, sha):
    return (record["program"], record["command"], record["sha256"]) == (program, command, sha) and (
        record["inputs"] == digest([program, command, sha]) and record["checksum"] == checksum(record["result"]))


def program():
    return hashlib.sha256(exe.read_bytes()).hexdigest()


def keep(phase, path, made_by, command, sha, produce, valid=lambda result: None):
    """The saved result if it matches, else a new one. Neither is used or saved unless valid
    accepts it."""
    record = load(path)
    if record is not None and matches(record, made_by, command, sha):
        valid(record["result"])
        return record["result"], False
    if record is not None and phase == "series":
        raise ValueError(f"MISMATCH {path} is a whole record of something else")
    result = produce()
    if program() != made_by:
        raise ValueError("MISMATCH the program changed during the run")
    valid(result)
    save(path, dict(commit=commit, program=made_by, command=command, inputs=digest([made_by, command, sha]), sha256=sha,
                    checksum=checksum(result), result=result))
    return result, True


def learn(command, data):
    return json.loads(subprocess.check_output(command, input=data))


def stream(phase, n, seed, made_by):
    """The pulls of one seed, made once for all its runs."""
    command = generator(n, seed)
    data = subprocess.check_output(command)
    if len(data) != 65536*n + 1:
        raise ValueError("MISMATCH length")
    sha = hashlib.sha256(data).hexdigest()
    keep(phase, directory(folder(phase, n, seed)) / "stream.json", made_by, command, sha,
         lambda: dict(command=command, sha256=sha, host=e2["host_id"], system=platform.system(),
                      machine=platform.machine(), ocaml=compiler, precision="float64"))
    return data


def run(phase, job, data, made_by):
    n, seed, arm, steps = job
    data = data[:steps+1]

    def valid(result):
        if result["stream_digest"] != hashlib.md5(data).hexdigest():
            raise ValueError("MISMATCH stream digest")
        if phase == "trial":
            repeats(job, result)

    result, new = keep(phase, folder(phase, n, seed) / f"{arm}.json", made_by, command(*job),
                       hashlib.sha256(data).hexdigest(), lambda: learn(command(*job), data), valid)
    print(n, seed, arm, result["processor_seconds"], result["failed"], "new" if new else "kept", flush=True)
    return result["processor_seconds"] if new else 0


def plain(result):
    """What a learner did, whatever compiler built it and whichever machine ran it. The record at a
    change, which has times of its own, counts by its own checksum."""
    own = {k: v for k, v in result.items() if k not in ("ocaml", "host_id")}
    if own.get("before") is not None:
        own["before"] = plain(own["before"])
    return checksum(own)


def repeats(job, result):
    """On the trial seeds everything but the smaller limit has run before and must repeat."""
    n, seed, arm, steps = job
    step = e2["config"]["selected"][str(n)].get(arm, 0)
    if arm in ("supplied", "found-wide"):
        old = f"e2-clock/choose/{n}-{seed}/{'restart' if arm == 'found-wide' else arm}.json"
    elif steps < 65536*n:
        old = f"e2/bracket/{n}-4-{seed}/bracket-{arm}-fixed-visits-pair-{step}.json"
    elif arm != "found-half" and seed == settings["trial"][0]:
        old = f"e2/development/{n}-4-{seed}/q1-{arm}-fixed-visits-pair-{step}.json"
    else:
        return
    if plain(json.loads((Path("runs") / old).read_text())["result"]) != plain(result):
        raise ValueError(f"MISMATCH record {old}")


def queue(own, workers, work):
    """Every job in order on so many processes. One that breaks stops none of the others, and
    then the whole piece reads as broken."""
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(work, job) for job in own]
    broken = [(job, f.exception()) for job, f in zip(own, futures) if f.exception()]
    for job, error in broken:
        print("broken", *job, repr(error), flush=True)
    if broken:
        raise ValueError(f"MISMATCH {len(broken)} of {len(own)} jobs broke")
    return [f.result() for f in futures]


def main():
    global commit, compiler
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=["trial", "series"], required=True)
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=2)
    parser.add_argument("--drawers", type=int, choices=sizes, nargs="+", default=sizes)
    parser.add_argument("--arms", choices=arms, nargs="+", default=arms)
    parser.add_argument("--seeds", type=int, nargs="+")
    args = parser.parse_args()
    if not set(args.seeds or []) <= set(seeds(args.phase)):
        parser.error("seed outside phase")
    check_commands()
    if git("status", "--porcelain", "--", *inputs):
        parser.error("commit inputs first")
    commit, made_by = git("rev-parse", "HEAD"), program()
    compiler = subprocess.check_output(["ocamlc", "-version"], text=True).strip()
    own = [job for job in jobs(args.phase)
           if job[0] in args.drawers and job[2] in args.arms and job[1] in (args.seeds or seeds(args.phase))]
    directory(root / args.phase)
    data = {key: stream(args.phase, *key, made_by) for key in sorted({job[:2] for job in own})}
    spent = queue(own, args.workers, lambda job: run(args.phase, job, data[job[:2]], made_by))
    print(f"{len(own)} runs whole, {sum(map(bool, spent))} new, {sum(spent)/3600:.2f} core-hours, program {made_by}", flush=True)


if __name__ == "__main__":
    main()
