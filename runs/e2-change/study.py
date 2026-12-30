"""Run the learners of runs/e2-fresh across a change of the workshop's structure, beside new
learners that start at the change. This script only runs learners and saves what they print.
tables.py applies the rule of settings.json.

Read structured settings, the records of runs/e2-fresh/trial and packed pairs. In an exclusive
checkout write fixed paths in runs/e2-change only, by the writer, the cache and the refusals of
runs/e2-fresh/study.py: create missing directories and files, accept real directories, replace
single-link regular files, and refuse links, FIFOs, devices and other kinds. No path arguments
or descriptor paths. Keep inputs and records unedited.

To add an arm, add an entry to "arms" in settings.json. Its "words" are further settings of
bin/e2.ml and its "start" is what change= does. "trial_sizes" takes the place of "sizes" in the
trial.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import platform
import subprocess

spec = importlib.util.spec_from_file_location("fresh", "runs/e2-fresh/study.py")
fresh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fresh)
e2, exe = fresh.e2, fresh.exe
directory, save, git = (e2[k] for k in ("directory", "save", "git"))
root = directory(Path("runs/e2-change"))
settings = json.loads((root / "settings.json").read_text())
arms, sizes = settings["arms"], (16, 64)
older = dict(oracle="oracle", handed="supplied", found="found-wide", lean="found-wide", trace="trace", gru="gru")
# Processor seconds of the usual stream, only to start the long ones first.
seconds = {(64, "found"): 85, (64, "lean"): 85, (16, "gru"): 54, (16, "trace"): 16, (64, "handed"): 15, (64, "oracle"): 10}
inputs = [*(p for p in fresh.inputs), "runs/e2-found/check.py", "runs/e2-fresh/trial", "runs/e2-copies/trial",
          *(str(root / p) for p in ("settings.json", "study.py", "tables.py", "check.py", "regenerate.sh"))]


def seeds(phase):
    """The seeds of a phase. All others are spent or belong to a later study."""
    if settings["trial"] != [20031, 20032, 20033] or settings["series"] != [20241, 20270]:
        raise ValueError("MISMATCH seeds")
    if phase == "trial":
        return settings["trial"]
    if settings["rule"]["deleted"] not in arms:
        raise ValueError("MISMATCH the series waits for the arms that remove items")
    first, last = settings["series"]
    return list(range(first, last+1))


def lengths(n):
    return n*settings["before"], n*settings["after"]


def sizes_of(arm, phase):
    return arms[arm].get("trial_sizes", arms[arm]["sizes"]) if phase == "trial" else arms[arm]["sizes"]


def command(n, seed, arm):
    before, after = lengths(n)
    own = arms[arm]
    return [str(exe), str(n), "4", str(seed), str(after), *settings["commands"][str(n)][own["source"]].split(),
            *own.get("words", "").split(), f"change={before}:{own['start']}"]


def generator(n, seed):
    return [str(exe), "--generate-change", str(n), "4", str(seed), *map(str, lengths(n))]


def earlier(n, source):
    """The words of runs/e2-fresh for this source, with room for the items handed over later."""
    own = [w for w in fresh.settings["commands"][str(n)][older[source]].split() if not w.startswith("after=")]
    if source == "handed":
        own[2] = str(5*n//8)
    if source == "lean":
        own.append("copies=first")
    return " ".join(own)


def check_commands():
    for n in sizes:
        if set(settings["commands"][str(n)]) != {own["source"] for arm, own in arms.items() if n in sizes_of(arm, "trial")}:
            raise ValueError(f"MISMATCH sources at {n}")
        for source, words in settings["commands"][str(n)].items():
            if words != earlier(n, source) or (n == 64 and source in fresh.cells):
                raise ValueError(f"MISMATCH command of {source} at {n}")


def jobs(phase):
    """Every run of a phase as size, seed and arm, the longest first."""
    out = [(n, seed, arm) for n in sizes for seed in seeds(phase) for arm in arms if n in sizes_of(arm, phase)]

    def cost(job):
        n, _, arm = job
        return seconds.get((n, arms[arm]["source"]), 0)*(2 if arms[arm]["start"] == "fresh" else 3)
    return sorted(out, key=lambda job: (-cost(job), job))


def folder(phase, n, seed):
    return root / phase / f"{n}-{seed}"


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def stream(phase, n, seed, made_by):
    """The pulls of one seed and the places of its drawers after the change."""
    command, (before, after) = generator(n, seed), lengths(n)
    data = subprocess.check_output(command)
    if len(data) != before + after + 2:
        raise ValueError("MISMATCH length")
    places = json.loads(subprocess.check_output([str(exe), "--places", str(n), "4", str(seed)]))
    result, _ = fresh.keep(
        phase, directory(folder(phase, n, seed)) / "stream.json", made_by, command, sha256(data),
        lambda: dict(command=command, sha256=sha256(data), before_sha256=sha256(data[:before+1]),
                     after_sha256=sha256(data[before+1:]), places=places, host=e2["host_id"], system=platform.system(),
                     machine=platform.machine(), ocaml=fresh.compiler, precision="float64"))
    if result["places"] != places:
        raise ValueError("MISMATCH places")
    return data, places


def repeats(n, seed, arm, before):
    """Until the change a learner that goes on is the one of runs/e2-fresh, or of runs/e2-copies
    if it removes copies. Both ran on the trial seeds. A limit it does not reach shows only in
    what is reserved for it."""
    source = arms[arm]["source"]
    study, name = ("e2-copies", "first-wide") if source == "lean" else ("e2-fresh", older[source])
    old = json.loads((Path("runs") / study / "trial" / f"{n}-{seed}" / f"{name}.json").read_text())["result"]
    skip = {"ocaml", "host_id", "after", "processor_seconds", "steps_per_second", "peak_heap_bytes"}
    if arms[arm]["source"] == "handed":
        skip |= {"head_reserved", "source_reserved"}
    if arms[arm]["start"] == "deleted":
        # Nothing has gone yet, and a learner that never removes prints no list of what went.
        if before["removals"] or any(before["silenced_by_host"]):
            raise ValueError(f"MISMATCH removals of {arm} before the change")
        skip |= {"removals", "silenced_by_host"}
    for k in (old.keys() | before.keys()) - skip:
        if old.get(k) != before.get(k):
            raise ValueError(f"MISMATCH {k} of {arm} before the change")


def run(phase, job, data, places, made_by):
    n, seed, arm = job

    def valid(result):
        if result["stream_digest"] != hashlib.md5(data).hexdigest() or result["places"] != places:
            raise ValueError("MISMATCH stream")
        if (result["before"] is None) != (arms[arm]["start"] == "fresh"):
            raise ValueError("MISMATCH start")
        if phase == "trial" and result["before"] is not None and not arms[arm].get("words"):
            repeats(n, seed, arm, result["before"])

    result, new = fresh.keep(phase, folder(phase, n, seed) / f"{arm}.json", made_by, command(*job), sha256(data),
                             lambda: fresh.learn(command(*job), data), valid)
    print(n, seed, arm, result["processor_seconds"], result["failed"], "new" if new else "kept", flush=True)
    return result["processor_seconds"] if new else 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=["trial", "series"], required=True)
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=2)
    parser.add_argument("--drawers", type=int, choices=sizes, nargs="+", default=sizes)
    parser.add_argument("--arms", choices=arms, nargs="+", default=list(arms))
    parser.add_argument("--seeds", type=int, nargs="+")
    args = parser.parse_args()
    if not set(args.seeds or []) <= set(seeds(args.phase)):
        parser.error("seed outside phase")
    check_commands()
    if git("status", "--porcelain", "--", *inputs):
        parser.error("commit inputs first")
    made_by = fresh.program()
    fresh.commit = git("rev-parse", "HEAD")
    fresh.compiler = subprocess.check_output(["ocamlc", "-version"], text=True).strip()
    own = [job for job in jobs(args.phase)
           if job[0] in args.drawers and job[2] in args.arms and job[1] in (args.seeds or seeds(args.phase))]
    directory(root / args.phase)
    data = {key: stream(args.phase, *key, made_by) for key in sorted({job[:2] for job in own})}
    spent = fresh.queue(own, args.workers, lambda job: run(args.phase, job, *data[job[:2]], made_by))
    print(f"{len(own)} runs whole, {sum(map(bool, spent))} new, {sum(spent)/3600:.2f} core-hours, program {made_by}", flush=True)


if __name__ == "__main__":
    main()
