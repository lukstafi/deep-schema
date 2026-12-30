"""The series on finding at 256 drawers: exact beliefs, handed items and found items at two limits,
on ten fresh streams. This script only runs learners and saves what they print. rule.py has the
rule and tables.py applies it.

The phase replay runs the same program on the development streams, where runs/e2-centre has the
records of these learners without the denser grid. Each run must repeat its record in every field,
or, on a prefix, in every block that ends there. It keeps a receipt with the new checks.

Read structured settings, the E2 pins, JSON records and packed pairs. In an exclusive checkout
write fixed paths in runs/e2-256 only, under the rules for files and records at the head of
runs/e2-fresh/study.py, whose functions do the writing. A whole record that does not match its
command, stream or program is refused and never overwritten. A run that was cut short runs again,
and a learner that failed keeps its record. The streams stay in memory, 134 MB for each seed, until
the last run ends, since the longest runs of all seeds go first.

--workers-file names a file that holds the number of processes, 1 to 8. It is read before each
run starts, so a batch can go down or up on its way. It is only read, and while it does not hold
such a number the last one stands. There is no other path argument.
"""
import argparse
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
import hashlib
import importlib.util
from itertools import count, takewhile
import json
from pathlib import Path
import platform
import resource
import subprocess
from threading import Lock

spec = importlib.util.spec_from_file_location("centre", "runs/e2-centre/study.py")
centre = importlib.util.module_from_spec(spec)
spec.loader.exec_module(centre)
fresh = centre.fresh
root = fresh.directory(Path("runs/e2-256"))
settings = json.loads((root / "settings.json").read_text())
n, pulls, sources = settings["drawers"], settings["pulls"], tuple(settings["sources"])
added, own_files = "grid=16", ("settings.json", "rule.py", "study.py", "tables.py", "check.py", "regenerate.sh")
new_fields = ("finest", "checks")
inputs = [*centre.inputs, "runs/e2-centre", *(str(root / p) for p in own_files)]


def seeds(phase):
    """The seeds of a phase. All others are spent or belong to a later study."""
    if settings["development"] != [20031, 20032, 20033] or settings["series"] != [20301, 20310]:
        raise ValueError("MISMATCH seeds")
    first, last = settings["series"]
    return settings["development"] if phase == "replay" else list(range(first, last + 1))


def command(drawers, seed, source, steps):
    return [*centre.command(drawers, seed, source, "centred", steps), added]


def generator(drawers, seed, steps):
    return [centre.exe, "--generate", str(drawers), "4", str(seed), str(steps)]


def check_commands():
    if (n, pulls) != (centre.big, centre.pulls[centre.big]):
        raise ValueError("MISMATCH size or length")
    for source in sources:
        if command(n, 1, source, pulls)[5:] != settings["commands"][source].split():
            raise ValueError(f"MISMATCH command of {source}")


def jobs(phase):
    """Every run of a phase as drawers, seed, source and pulls, the longest first."""
    if phase == "series":
        return [(n, seed, source, pulls) for source in sources for seed in seeds(phase)]
    first, *rest = seeds(phase)
    return [(n, first, source, pulls) for source in sources] + [(n, seed, source, settings["prefix"]) for source in sources for seed in rest] + [
        (m, seed, source, centre.pulls[m]) for m in reversed(centre.small) for source in sources for seed in seeds(phase)]


def path(phase, drawers, seed, source):
    return root / phase / (str(seed) if phase == "series" else f"{drawers}-{seed}") / f"{source}.json"


def dense_grid(steps):
    """The checks of the finest grid that fit so many pulls."""
    every = (round(1000*2**(j/16)) for j in count())
    return [*takewhile(lambda at: at + centre.block <= steps, every)]


def nested(result, drawers, steps):
    """The denser grid is whole, gives the arrival that was saved, and holds every check of the
    usual one, with the same error to the last bit."""
    dense = {row[0]: row[1] for row in result["checks"]}
    if [row[0] for row in result["checks"]] != dense_grid(steps):
        raise ValueError("MISMATCH checks of the denser grid")
    if any(dense.get(b[0]) != b[1] for b in result["blocks"]):
        raise ValueError("MISMATCH checks of the two grids")
    if centre.arrives(result["checks"], centre.pin(drawers)) != result["finest"]:
        raise ValueError("MISMATCH arrival on the denser grid")


def acceptable(result, md5, steps, drawers=n):
    """Refuse a run of another stream or one that says neither that it ended nor that it failed."""
    if result["stream_digest"] != md5:
        raise ValueError("MISMATCH stream digest")
    if result["failed"] is None:
        if result["head_updates"] != steps:
            raise ValueError("MISMATCH an unfinished run")
        nested(result, drawers, steps)
    elif any(result[grid] is not None for grid in settings["grids"]):
        raise ValueError("MISMATCH a failed run that arrives")


def repeats(result, old, steps, whole):
    """Whether a run did all that the record says, the checks it adds left out."""
    plain = {k: v for k, v in result.items() if k not in new_fields}
    return fresh.plain(plain) == fresh.plain(old) if whole else centre.begins(plain, old, steps)


class Stream:
    """The pulls of one seed, made when a run first needs them. Their digests are kept with the
    series, so that a series taken up again makes no stream for the runs it has."""
    def __init__(self, phase, drawers, seed, steps, made_by):
        self.phase, self.command, self.made_by, self.lock = phase, generator(drawers, seed, steps), made_by, Lock()
        self.length = (2 if drawers == n else 1)*(steps + 1)
        self.receipt, self.bytes = path(phase, drawers, seed, "stream"), None

    def data(self):
        with self.lock:
            if self.bytes is None:
                data = subprocess.check_output(self.command)
                if len(data) != self.length:
                    raise ValueError("MISMATCH length")
                self.bytes = data
            return self.bytes

    def digests(self):
        record = fresh.load(self.receipt) if self.phase == "series" else None
        if record is not None:
            if not fresh.matches(record, self.made_by, self.command, record["result"]["sha256"]):
                raise ValueError(f"MISMATCH {self.receipt} is a whole record of something else")
            return record["result"]["sha256"], record["result"]["md5"]
        data = self.data()
        sha, md5 = hashlib.sha256(data).hexdigest(), hashlib.md5(data).hexdigest()
        if self.phase == "series":
            with self.lock:
                fresh.directory(self.receipt.parent)
                fresh.keep("series", self.receipt, self.made_by, self.command, sha,
                           lambda: dict(command=self.command, sha256=sha, md5=md5, host=fresh.e2["host_id"], system=platform.system(),
                                        machine=platform.machine(), ocaml=fresh.compiler, precision="float64"))
        return sha, md5


def work(phase, job, stream, made_by):
    drawers, seed, source, steps = job
    own, (sha, md5) = command(*job), stream.digests()

    def learn():
        data = stream.data()
        if hashlib.sha256(data).hexdigest() != sha:
            raise ValueError("MISMATCH stream")
        result = fresh.learn(own, data)
        acceptable(result, md5, steps, drawers)
        return result

    kept = path(phase, drawers, seed, source)
    fresh.directory(kept.parent)
    if phase == "series":
        result, new = fresh.keep("series", kept, made_by, own, sha, learn, lambda result: acceptable(result, md5, steps))
    else:
        there, old = centre.path(drawers, seed, source, "centred"), centre.saved(drawers, seed, source, "centred")
        whole = steps == centre.pulls[drawers]

        def produce():
            result = learn()
            if not repeats(result, old, steps, whole):
                raise ValueError(f"MISMATCH replay of {there}")
            return dict(repeats=str(there), pulls=steps, plain=fresh.plain(old), md5=md5,
                        **{k: result[k] for k in ("failed", "T", "fine", *new_fields, "processor_seconds", "steps_per_second", "peak_heap_bytes")})

        def valid(result):
            if (result["repeats"], result["pulls"], result["plain"]) != (str(there), steps, fresh.plain(old)):
                raise ValueError(f"MISMATCH receipt of {there}")

        result, new = fresh.keep("series", kept, made_by, own, sha, produce, valid)
    told = (k for grid in settings["grids"] for k in (grid, result[grid])) if result["failed"] is None else ("failed at", result["failed"])
    print(*job, *told, "seconds", round(result["processor_seconds"]), "new" if new else "kept", flush=True)
    return result["processor_seconds"] if new else 0


def limit(workers, file):
    """The number of processes now."""
    last = workers

    def now():
        nonlocal last
        if file is not None:
            try:
                last = {str(k): k for k in range(1, 9)}.get(file.read_text().strip(), last)
            except (OSError, UnicodeDecodeError):
                pass
        return last
    return now


def queue(own, now, do, pause=20):
    """Every job in order, with as many at once as now() says. One that breaks stops none of the
    others, and then the whole piece reads as broken."""
    left, running, done, broken = list(own), {}, [], []
    with ThreadPoolExecutor(max_workers=8) as pool:
        while left or running:
            while left and len(running) < now():
                job = left.pop(0)
                running[pool.submit(do, job)] = job
            for f in wait(running, timeout=pause, return_when=FIRST_COMPLETED).done:
                job = running.pop(f)
                if f.exception():
                    broken.append(job)
                    print("broken", *job, repr(f.exception()), flush=True)
                else:
                    done.append(f.result())
    if broken:
        raise ValueError(f"MISMATCH {len(broken)} of {len(own)} jobs broke")
    return done


def replayed(made_by):
    """Refuse a program that has not repeated every record."""
    for drawers, seed, source, steps in jobs("replay"):
        record = fresh.load(path("replay", drawers, seed, source))
        if (record is None or not fresh.matches(record, made_by, command(drawers, seed, source, steps), record["sha256"])
                or record["result"]["plain"] != fresh.plain(centre.saved(drawers, seed, source, "centred"))):
            raise ValueError(f"MISMATCH this program has no replay of {source} on {drawers}-{seed}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=("replay", "series"), required=True)
    parser.add_argument("--workers", type=int, choices=range(1, 9), default=3)
    parser.add_argument("--workers-file", type=Path)
    parser.add_argument("--drawers", type=int, nargs="+", choices=(*centre.small, n), default=(*centre.small, n))
    parser.add_argument("--sources", nargs="+", choices=sources, default=sources)
    parser.add_argument("--seeds", type=int, nargs="+")
    args = parser.parse_args()
    if not set(args.seeds or []) <= set(seeds(args.phase)):
        parser.error("seed outside phase")
    check_commands()
    if fresh.git("status", "--porcelain", "--", *inputs):
        parser.error("commit inputs first")
    fresh.commit, made_by = fresh.git("rev-parse", "HEAD"), fresh.program()
    if args.phase == "series":
        if not fresh.git("branch", "--remotes", "--contains", "HEAD"):
            parser.error("push the rule first")
        replayed(made_by)
    fresh.compiler = subprocess.check_output(["ocamlc", "-version"], text=True).strip()
    fresh.directory(root / args.phase)
    own = [job for job in jobs(args.phase) if job[0] in args.drawers and job[2] in args.sources and job[1] in (args.seeds or seeds(args.phase))]
    streams = {(d, s, k): Stream(args.phase, d, s, k, made_by) for d, s, _, k in own}
    spent = queue(own, limit(args.workers, args.workers_file), lambda job: work(args.phase, job, streams[job[0], job[1], job[3]], made_by))
    used = resource.getrusage(resource.RUSAGE_CHILDREN)
    print(f"{len(own)} runs whole, {sum(map(bool, spent))} new, {sum(spent)/3600:.2f} core-hours of learners, "
          f"{(used.ru_utime + used.ru_stime)/3600:.2f} with the streams, program {made_by}", flush=True)


if __name__ == "__main__":
    main()
