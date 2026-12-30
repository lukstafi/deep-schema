"""A first look at 256 drawers: exact beliefs, handed items and found items at two limits, on
three development streams four times the usual length. This script only runs learners and saves
what they print. tables.py makes the tables.

Read structured settings, the E2 pins, JSON records and packed pairs. In an exclusive checkout
write fixed paths in runs/e2-look only, under the rules for files and records at the head of
runs/e2-fresh/study.py, whose functions do the writing. A whole record that does not match its
command, stream or program is refused and never overwritten. One cut short by an interruption
runs again. No path arguments.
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
root = fresh.directory(Path("runs/e2-look"))
settings = json.loads((root / "settings.json").read_text())
n, steps, arms = settings["drawers"], settings["pulls"], tuple(settings["arms"])
exe = str(fresh.exe)
inputs = [*fresh.inputs, *(str(root / p) for p in ("settings.json", "look.py", "regenerate.sh"))]


def pins():
    rows = (line.split("#")[0].partition("=") for line in Path("reference/expected.txt").read_text().splitlines())
    names = {f"workshop.threshold.{m}.pinned": m for m in (16, 64, 256)}
    return {names[k.strip()]: v.strip() for k, _, v in rows if k.strip() in names}


def seeds():
    if settings["seeds"] != [20031, 20032, 20033]:
        raise ValueError("MISMATCH seeds")
    return settings["seeds"]


def command(seed, arm):
    return [exe, str(n), "4", str(seed), str(steps), *settings["commands"][arm].split()]


def generator(seed):
    return [exe, "--generate", str(n), "4", str(seed), str(steps)]


def check_commands():
    """Each command is that of the fresh series at 64 drawers, with the size's own limit and
    threshold. For an arm without items the limit has no effect."""
    pin = pins()
    if (n, steps, settings["usual"]) != (256, 4*65536*256, 65536*256):
        raise ValueError("MISMATCH size or length")
    for arm in arms:
        words = fresh.settings["commands"]["64"][arm].split()
        words[2] = str(2*n if arm == "found-wide" else n//2)
        if words[6] != pin[64]:
            raise ValueError("MISMATCH threshold at 64")
        words[6] = pin[n]
        if settings["commands"][arm].split() != words:
            raise ValueError(f"MISMATCH command of {arm}")


def folder(seed):
    return root / str(seed)


def ready(made_by=None):
    """Whether the handed items arrive on most seeds, from their records alone. Each must be whole,
    from its own command and stream and from one program, the one given if any."""
    times, programs = [], set() if made_by is None else {made_by}
    for seed in seeds():
        record, stream = (fresh.load(folder(seed) / f"{name}.json") for name in ("supplied", "stream"))
        if record is None or stream is None:
            raise ValueError("MISMATCH the handed items have not run on every seed")
        for own, line in ((stream, generator(seed)), (record, command(seed, "supplied"))):
            programs.add(own["program"])
            if not fresh.matches(own, own["program"], line, stream["sha256"]):
                raise ValueError(f"MISMATCH record of the handed items on {seed}")
        times.append(record["result"]["T"])
    if len(programs) != 1:
        raise ValueError("MISMATCH programs of the handed items")
    return 2*sum(t is not None for t in times) > len(times)


def work(job, made_by):
    """One run. The stream is made again for each, so that no more than one waits in memory
    for each process."""
    seed, arm = job
    data = subprocess.check_output(generator(seed))
    if len(data) != 2*(steps + 1):
        raise ValueError("MISMATCH length")
    sha = hashlib.sha256(data).hexdigest()

    def valid(result):
        if result["stream_digest"] != hashlib.md5(data).hexdigest():
            raise ValueError("MISMATCH stream digest")

    def receipt():
        return dict(command=generator(seed), sha256=sha, host=fresh.e2["host_id"], system=platform.system(),
                    machine=platform.machine(), ocaml=fresh.compiler, precision="float64")

    own = fresh.directory(folder(seed))
    if arm == "stream":
        fresh.keep("series", own / "stream.json", made_by, generator(seed), sha, receipt)
        return 0
    result, new = fresh.keep("series", own / f"{arm}.json", made_by, command(seed, arm), sha,
                             lambda: fresh.learn(command(seed, arm), data), valid)
    print(seed, arm, "T", result["T"], "finer", result["fine"], "final", result["final"] and result["final"][1],
          "items", len(result.get("items", [])), "seconds", round(result["processor_seconds"]), "new" if new else "kept", flush=True)
    return result["processor_seconds"] if new else 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=list(settings["phases"]), required=True)
    parser.add_argument("--workers", type=int, choices=(1, 2, 3), default=2)
    parser.add_argument("--seeds", type=int, nargs="+", choices=seeds(), default=seeds())
    args = parser.parse_args()
    if len({*args.seeds}) != len(args.seeds):
        parser.error("name each seed once")
    check_commands()
    if fresh.git("status", "--porcelain", "--", *inputs):
        parser.error("commit inputs first")
    fresh.commit, made_by = fresh.git("rev-parse", "HEAD"), fresh.program()
    if args.phase == "found" and not ready(made_by):
        parser.error("the handed items miss on most seeds, so the look stops here")
    fresh.compiler = subprocess.check_output(["ocamlc", "-version"], text=True).strip()
    jobs = [(seed, arm) for arm in settings["phases"][args.phase] for seed in args.seeds]
    if args.phase == "first":
        jobs += [(seed, "stream") for seed in args.seeds]
    spent = fresh.queue(jobs, args.workers, lambda job: work(job, made_by))
    print(f"{len(jobs)} jobs whole, {sum(spent)/3600:.2f} core-hours, program {made_by}", flush=True)


if __name__ == "__main__":
    main()
