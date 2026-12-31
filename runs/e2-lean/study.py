"""The series on the smallest learner that finds its own items, across a change at 64 drawers:
three arms on 30 fresh streams. This script only runs learners and saves what they print.
tables.py applies the rule.

Three phases, in this order. replay runs the arms on one development stream, where runs/e2-pair
has their records. Each must repeat its record in every figure but the machine's, and leaves a
receipt. streams makes each fresh stream and saves its digests and places. series runs the
learners. It refuses a program without the replays and a seed without its stream's record.

Every piece starts on a clean tree, untracked files included, and the last two phases on a commit
that is pushed. So commit what one piece wrote before the next. A run that is there is kept. One
that was cut short leaves no whole record: remove what is left of it, and it runs again.

Read structured settings, JSON records and packed pairs. In an exclusive checkout write fixed
paths in runs/e2-lean only, under the rules for files and records at the head of
runs/e2-fresh/study.py, whose functions do the writing. A whole record that does not match its
command, stream or program is refused and never overwritten.

--workers-file names a file that holds the number of processes, 1 to 8. It is read before each
run starts, as in runs/e2-256/study.py. There is no other path argument.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import platform
import subprocess


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    out = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(out)
    return out


pair, batches = module("pair", "runs/e2-pair/study.py"), module("batches", "runs/e2-256/study.py")
change, fresh = pair.change, pair.fresh
root = fresh.directory(Path("runs/e2-lean"))
settings = json.loads((root / "settings.json").read_text())
n, arms = settings["drawers"], settings["arms"]
before, after = change.lengths(n)


def seeds(phase):
    """The seeds of a phase. All others are spent or belong to a later study."""
    if (n, settings["development"], settings["series"]) != (64, 20031, [20271, 20300]):
        raise ValueError("MISMATCH size or seeds")
    first, last = settings["series"]
    return [settings["development"]] if phase == "replay" else list(range(first, last + 1))


def command(seed, arm):
    own = arms[arm]
    return [pair.exe, str(n), "4", str(seed), str(after), *settings["command"].split(), *own.get("words", "").split(),
            f"change={before}:{own['start']}"]


def check_commands():
    for arm in arms:
        if command(1, arm) != pair.command(n, 1, "lean", f"{arm.removeprefix('lean-')}-centred", "changed"):
            raise ValueError(f"MISMATCH command of {arm}")


def path(phase, seed, name):
    return root / phase / f"{n}-{seed}" / f"{name}.json"


def older(seed, arm):
    """Where runs/e2-pair has this run, and what it says."""
    there = pair.path(n, seed, "lean", f"{arm.removeprefix('lean-')}-centred", "changed")
    record = fresh.load(there)
    if record is None or not fresh.matches(record, record["program"], command(seed, arm), record["sha256"]):
        raise ValueError(f"MISMATCH record {there}")
    return there, record["result"]


def make(seed):
    data = subprocess.check_output(change.generator(n, seed))
    if len(data) != before + after + 2:
        raise ValueError("MISMATCH length")
    return data, hashlib.sha256(data).hexdigest()


def stream(seed, made_by):
    """The digests of a fresh stream and the places of its drawers after the change."""
    own, (data, sha) = change.generator(n, seed), make(seed)
    places = json.loads(subprocess.check_output([pair.exe, "--places", str(n), "4", str(seed)]))
    halves = {k: hashlib.sha256(part).hexdigest() for k, part in (("before_sha256", data[:before+1]), ("after_sha256", data[before+1:]))}

    def valid(result):
        if result["places"] != places:
            raise ValueError("MISMATCH places")

    kept = path("series", seed, "stream")
    fresh.directory(kept.parent)
    _, new = fresh.keep("series", kept, made_by, own, sha, lambda: dict(
        command=own, sha256=sha, **halves, places=places, host=fresh.e2["host_id"], system=platform.system(),
        machine=platform.machine(), ocaml=fresh.compiler, precision="float64"), valid)
    print(seed, "stream", "new" if new else "kept", flush=True)
    return 0


def acceptable(result, md5, places, start):
    """Refuse a run of another stream, or one that says neither that it ended nor that it failed."""
    if result["stream_digest"] != md5 or result["places"] != places:
        raise ValueError("MISMATCH stream")
    if (result["before"] is None) != (start == "fresh"):
        raise ValueError("MISMATCH start")
    if result["failed"] is None:
        if result["final"] is None or result["final"][0] != after - 10000:
            raise ValueError("MISMATCH an unfinished run")
    elif (result["T"], result["fine"]) != (None, None):
        raise ValueError("MISMATCH a failed run that arrives")


def work(phase, job, made_by):
    """One run. The stream is made again for each, so that no more than one waits in memory for
    each process."""
    (seed, arm), own, (data, sha) = job, command(*job), make(job[0])
    md5, kept = hashlib.md5(data).hexdigest(), path(phase, seed, arm)
    fresh.directory(kept.parent)
    if phase == "series":
        made = fresh.load(path(phase, seed, "stream"))
        if made is None or not fresh.matches(made, made_by, change.generator(n, seed), sha):
            raise ValueError(f"MISMATCH no record of the stream of {seed}")
        result, new = fresh.keep("series", kept, made_by, own, sha, lambda: fresh.learn(own, data),
                                 lambda result: acceptable(result, md5, made["result"]["places"], arms[arm]["start"]))
    else:
        there, old = older(seed, arm)

        def produce():
            result = fresh.learn(own, data)
            if pair.plain(result) != pair.plain(old):
                raise ValueError(f"MISMATCH replay of {there}")
            return dict(repeats=str(there), plain=pair.plain(result), host=fresh.e2["host_id"],
                        **{k: result[k] for k in ("failed", "T", "fine", "processor_seconds", "steps_per_second", "peak_heap_bytes")})

        def valid(result):
            if (result["repeats"], result["plain"]) != (str(there), pair.plain(old)):
                raise ValueError(f"MISMATCH receipt of {there}")

        result, new = fresh.keep("series", kept, made_by, own, sha, produce, valid)
    print(*job, "failed" if result["failed"] is not None else f"T {result['T']} finer {result['fine']}",
          "seconds", round(result["processor_seconds"]), "new" if new else "kept", flush=True)
    return result["processor_seconds"] if new else 0


def replayed(made_by):
    """Refuse a program that has not repeated every arm."""
    for seed in seeds("replay"):
        for arm in arms:
            record = fresh.load(path("replay", seed, arm))
            if record is None or not fresh.matches(record, made_by, command(seed, arm), record["sha256"]) or (
                    record["result"]["plain"] != pair.plain(older(seed, arm)[1])):
                raise ValueError(f"MISMATCH this program has no replay of {arm}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=("replay", "streams", "series"), required=True)
    parser.add_argument("--workers", type=int, choices=range(1, 9), default=4)
    parser.add_argument("--workers-file", type=Path)
    parser.add_argument("--seeds", type=int, nargs="+")
    args = parser.parse_args()
    if not set(args.seeds or []) <= set(seeds(args.phase)) or len(set(args.seeds or [])) != len(args.seeds or []):
        parser.error("seed outside phase or named twice")
    check_commands()
    if fresh.git("status", "--porcelain"):
        parser.error("commit everything first, the records of the last piece too")
    fresh.commit, made_by = fresh.git("rev-parse", "HEAD"), fresh.program()
    fresh.compiler = subprocess.check_output(["ocamlc", "-version"], text=True).strip()
    if args.phase != "replay":
        if not fresh.git("branch", "--remotes", "--contains", "HEAD"):
            parser.error("push first")
        replayed(made_by)
    now, chosen = batches.limit(args.workers, args.workers_file), args.seeds or seeds(args.phase)
    fresh.directory(root / ("replay" if args.phase == "replay" else "series"))
    if args.phase == "streams":
        batches.queue([(seed,) for seed in chosen], now, lambda job: stream(*job, made_by))
        print(f"{len(chosen)} streams whole, program {made_by}", flush=True)
        return
    # The fresh start is the shortest run, so a seed's other two start first.
    own = [(seed, arm) for seed in chosen for arm in sorted(arms, key=lambda arm: arms[arm]["start"] == "fresh")]
    spent = batches.queue(own, now, lambda job: work(args.phase, job, made_by))
    print(f"{len(own)} runs whole, {sum(map(bool, spent))} new, {sum(spent)/3600:.2f} core-hours, program {made_by}", flush=True)


if __name__ == "__main__":
    main()
