"""Centred heads and the removal of stale items together, beside each alone, in a world that
changes and in one that does not. This script only runs learners and saves what they print.
tables.py makes the tables and applies the rule of settings.json.

Read structured settings, JSON records and packed pairs. In an exclusive checkout write fixed
paths in runs/e2-pair only, under the rules for files and records at the head of
runs/e2-fresh/study.py, whose functions do the writing. A whole record that does not match its
command, stream or program is refused and never overwritten. One cut short by an interruption
runs again. No path arguments.

An arm without centred heads ran before in runs/e2-change/trial. It runs again, must repeat that
record, and leaves a receipt here and no second copy.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import platform
import subprocess

spec = importlib.util.spec_from_file_location("change", "runs/e2-change/study.py")
change = importlib.util.module_from_spec(spec)
spec.loader.exec_module(change)
fresh = change.fresh
root = fresh.directory(Path("runs/e2-pair"))
settings = json.loads((root / "settings.json").read_text())
arms, sources, seeds, sizes = settings["arms"], settings["sources"], settings["seeds"], change.sizes
exe = str(fresh.exe)
inputs = [*change.inputs, "runs/e2-change/trial", *(str(root / p) for p in ("settings.json", "study.py", "regenerate.sh"))]
if seeds != change.settings["trial"]:
    raise ValueError("MISMATCH seeds")


def centred(arm):
    return "step=centred" in arms[arm]["words"].split()


def command(n, seed, source, arm, world):
    before, after = change.lengths(n)
    own, words = arms[arm], change.settings["commands"][str(n)][source].split()
    length, how = (after, [f"change={before}:{own['start']}"]) if world == "changed" else (n*settings["steady"], [])
    return [exe, str(n), "4", str(seed), str(length), *words, *own["words"].split(), *how]


def generator(n, seed, world):
    return change.generator(n, seed) if world == "changed" else [
        exe, "--generate", str(n), "4", str(seed), str(n*settings["steady"])]


def path(n, seed, source, arm, world):
    folder = root / f"{n}-{seed}"
    if world == "steady":
        return folder / f"{source}-{arm}-steady.json"
    return folder / f"{source}-{arm}{'' if centred(arm) else '-repeats'}.json"


def older(n, seed, source, arm):
    """The recorded result of an arm without centred heads."""
    record = fresh.load(change.folder("trial", n, seed) / f"{source}-{arm}.json")
    if not fresh.matches(record, record["program"], command(n, seed, source, arm, "changed"), record["sha256"]):
        raise ValueError(f"MISMATCH record of {n} {seed} {source} {arm}")
    return record["result"]


def made(r):
    """All that a learner did to its items, before the change too. The heads have no part in it."""
    if r is None:
        return None
    return dict(items=r.get("items"), growth=r["growth"], removals=r.get("removals"), silenced=r.get("silenced_by_host"),
                errors=[[b[0], b[7]] for b in (*r["blocks"], r["final"])], before=made(r.get("before")))


def plain(r):
    """What a learner did, without the machine's times, which the record at the change has too."""
    if r["before"] is None:
        return fresh.plain(r)
    return fresh.plain(dict(r, before=fresh.plain(r["before"])))


def jobs():
    """Every run as size, seed, source, arm and world, the longest first."""
    out = [(n, seed, source, arm, "changed") for n in sizes for seed in seeds for source in sources for arm in sources[source]]
    out += [(n, seed, source, arm, "steady") for n in sizes for seed in seeds for source in ("found", "lean")
            for arm in settings["steady_arms"]]
    return sorted(out, key=lambda job: (-job[0], job[2] == "oracle", arms[job[3]]["start"] == "fresh", job))


def work(job, made_by):
    """One run. The stream is made again for each, so that no more than one waits in memory for
    each process."""
    n, seed, source, arm, world = job
    name, own = " ".join(map(str, job)), command(*job)
    data = subprocess.check_output(generator(n, seed, world))
    sha, md5 = hashlib.sha256(data).hexdigest(), hashlib.md5(data).hexdigest()
    if len(data) != (sum(change.lengths(n)) + 2 if world == "changed" else n*settings["steady"] + 1):
        raise ValueError("MISMATCH length")
    old = older(n, seed, source, arm.replace("-centred", "").removesuffix("-means")) if world == "changed" else None

    def whole(result):
        if result["stream_digest"] != md5 or result["failed"] is not None:
            raise ValueError(f"MISMATCH an unfinished run or another stream {name}")
        if old is not None and made(old) != made(result):
            raise ValueError(f"MISMATCH items under the two steps {name}")

    def produce():
        result = fresh.learn(own, data)
        if centred(arm):
            return result
        whole(result)
        if plain(result) != plain(old):
            raise ValueError(f"MISMATCH replay of {name}")
        return dict(repeats=str(change.folder("trial", n, seed) / f"{source}-{arm}.json"), plain=plain(old),
                    processor_seconds=result["processor_seconds"])

    def valid(result):
        if centred(arm):
            whole(result)
        elif result["plain"] != plain(old):
            raise ValueError(f"MISMATCH receipt of {name}")

    kept = path(*job)
    fresh.directory(kept.parent)
    result, new = fresh.keep("series", kept, made_by, own, sha, produce, valid)
    told = f"T {result['T']} finer {result['fine']} final {result['final'][1]:.6f}" if centred(arm) else "repeats"
    print(name, told, "seconds", round(result["processor_seconds"]), "new" if new else "kept", flush=True)
    return result["processor_seconds"] if new else 0


def receipts(n, seed, world, made_by):
    """The generator, digest and machine of a stream, once for a study."""
    own = generator(n, seed, world)
    sha = hashlib.sha256(subprocess.check_output(own)).hexdigest()
    fresh.keep("series", fresh.directory(root / f"{n}-{seed}") / f"stream-{world}.json", made_by, own, sha,
               lambda: dict(command=own, sha256=sha, host=fresh.e2["host_id"], system=platform.system(),
                            machine=platform.machine(), ocaml=fresh.compiler, precision="float64"))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, choices=(1, 2, 3), default=3)
    parser.add_argument("--drawers", type=int, nargs="+", choices=sizes, default=sizes)
    parser.add_argument("--sources", nargs="+", choices=list(sources), default=list(sources))
    parser.add_argument("--worlds", nargs="+", choices=("changed", "steady"), default=("changed", "steady"))
    parser.add_argument("--seeds", type=int, nargs="+", choices=seeds, default=seeds)
    args = parser.parse_args()
    if fresh.git("status", "--porcelain", "--", *inputs):
        parser.error("commit inputs first")
    fresh.commit, made_by = fresh.git("rev-parse", "HEAD"), fresh.program()
    fresh.compiler = subprocess.check_output(["ocamlc", "-version"], text=True).strip()
    own = [job for job in jobs() if job[0] in args.drawers and job[1] in args.seeds and job[2] in args.sources and job[4] in args.worlds]
    fresh.queue(sorted({(*job[:2], job[4]) for job in own}), args.workers, lambda key: receipts(*key, made_by))
    spent = fresh.queue(own, args.workers, lambda job: work(job, made_by))
    print(f"{len(own)} runs whole, {sum(map(bool, spent))} new, {sum(spent)/3600:.2f} core-hours, program {made_by}", flush=True)


if __name__ == "__main__":
    main()
