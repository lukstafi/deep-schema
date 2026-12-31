"""Does the faster search of runs/e2-search work in a world that changes? Learners whose handles
look again and again, beside the recorded ones. This script only runs learners and saves what they
print. tables.py makes the tables and applies the rule of settings.json.

Read structured settings, JSON records and packed pairs. In an exclusive checkout write fixed paths
in runs/e2-again only, under the rules for files and records at the head of runs/e2-fresh/study.py,
whose functions do the writing. A whole record that does not match its command, stream or program is
refused and never overwritten. One cut short by an interruption runs again. No path arguments.

A command is the recorded one of runs/e2-search or runs/e2-pair with the words of its arm and the
finer grid. An arm that ran before must repeat its record there in all but that grid. The records
came from another machine, so numbers may differ by 1e-9 of their size and counts may not.
"""
import argparse
import hashlib
import importlib.util
import json
from math import isclose
from pathlib import Path
import platform
import subprocess


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    out = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(out)
    return out


pair, search = module("pair", "runs/e2-pair/study.py"), module("search", "runs/e2-search/study.py")
fresh, change = pair.fresh, pair.change
root = fresh.directory(Path("runs/e2-again"))
settings = json.loads((root / "settings.json").read_text())
arms, seeds, sizes = settings["arms"], settings["seeds"], settings["drawers"]
exe, usual, after, grid = str(fresh.exe), settings["before"], settings["after"], settings["grid"]
machine, finer = ("ocaml", "host_id", "processor_seconds", "steps_per_second", "peak_heap_bytes"), ("finest", "checks")
inputs = [*dict.fromkeys([*pair.inputs, *search.inputs, "runs/e2-pair", "runs/e2-search"]),
          *(str(root / p) for p in ("settings.json", "rule.py", "study.py", "tables.py", "regenerate.sh"))]
if seeds != pair.seeds or seeds != search.seeds or usual + after != pair.settings["steady"]:
    raise ValueError("MISMATCH seeds or lengths")


def split(n, world):
    """The pulls before the change, None if there is none."""
    return {"changed": usual*n, "shifted": (usual + settings["shift"])*n}.get(world)


def command(n, seed, world, arm, finely=True):
    """The recorded command of this world with the words of the arm."""
    own, more = arms[arm], [grid] if finely else []
    if world == "usual":
        words = search.command(n, seed, "first-half", "waiting", usual*n)
        if arm == "waiting":
            return [*words, *more]
        # A learner that drops stale items takes no blocks after an admission.
        words = [w for w in words if not w.startswith("after=")]
        added = [w for w in own["words"].split() if w not in words]
        keys = {w.split("=")[0] for w in added}
        return [*(w for w in words if w.split("=")[0] not in keys), *added, *more]
    base = change.settings["commands"][str(n)]["lean"].split()
    start = own.get("start", "kept")
    length, how = (usual + after)*n if world == "long" else after*n, []
    if world != "long":
        how = [f"change={split(n, world)}:{start}"]
    return [exe, str(n), "4", str(seed), str(length), *base, *own["words"].split(), *more, *how]


def generator(n, seed, world):
    at = split(n, world)
    if at is None:
        return [exe, "--generate", str(n), "4", str(seed), str((usual + after if world == "long" else usual)*n)]
    return [exe, "--generate-change", str(n), "4", str(seed), str(at), str(after*n)]


def pulls(n, world):
    """The bytes of a stream."""
    at = split(n, world)
    return at + after*n + 2 if at is not None else (usual + after if world == "long" else usual)*n + 1


def moved(new, old, where=""):
    """The places at which a result differs from a recorded one, but for the machine's figures and
    the finer grid."""
    if isinstance(old, dict) and isinstance(new, dict):
        a, b = ({k: v for k, v in r.items() if k not in machine and k not in finer} for r in (new, old))
        if a.keys() != b.keys():
            return [f"{where} has keys {sorted(a.keys() ^ b.keys())}"]
        return [line for k in b for line in moved(a[k], b[k], f"{where} {k}")]
    if isinstance(old, list) and isinstance(new, list):
        if len(old) != len(new):
            return [f"{where} has {len(new)} entries for {len(old)}"]
        return [line for i, (a, b) in enumerate(zip(new, old)) for line in moved(a, b, f"{where} {i}")]
    if isinstance(old, float) and isinstance(new, (int, float)) or isinstance(new, float) and isinstance(old, int):
        return [] if isclose(new, old, rel_tol=1e-9) else [f"{where} {new} for {old}"]
    return [] if new == old and type(new) is type(old) else [f"{where} {new} for {old}"]


def older(n, seed, world, arm):
    """Where the same learner ran before on the same stream, and its result."""
    if arm == "waiting":
        return search.path(n, seed, "first-half", "waiting", usual*n), search.saved(n, seed, "first-half", "waiting", usual*n)
    if (world, arm) == ("changed", "slower"):
        where = pair.path(n, seed, "lean", "weeded-centred", "changed")
        record = fresh.load(where)
        if not fresh.matches(record, record["program"], pair.command(n, seed, "lean", "weeded-centred", "changed"), record["sha256"]):
            raise ValueError(f"MISMATCH record {where}")
        return where, record["result"]
    return None, None


def path(n, seed, world, arm):
    return root / f"{n}-{seed}" / f"{world}-{arm}.json"


def jobs():
    """Every run as size, seed, world and arm, the longest first."""
    out = [(n, seed, world, arm) for n in sizes for seed in seeds for arm, own in arms.items() for world in own["worlds"]]
    return sorted(out, key=lambda job: (-job[0], job[2] == "usual", arms[job[3]].get("start") == "fresh", job))


def work(job, made_by, replay=False):
    """One run. The stream is made again for each, so that no more than one waits in memory for
    each process. A replay has the recorded command and leaves a receipt."""
    n, seed, world, arm = job
    name, own = " ".join(map(str, job)), command(*job, finely=not replay)
    data = subprocess.check_output(generator(n, seed, world))
    sha, md5 = hashlib.sha256(data).hexdigest(), hashlib.md5(data).hexdigest()
    if len(data) != pulls(n, world):
        raise ValueError("MISMATCH length")
    there, old = older(*job)

    def whole(result):
        if (result["stream_digest"], result["failed"]) != (md5, None):
            raise ValueError(f"MISMATCH an unfinished run or another stream {name}")
        if old is not None and (lines := moved(result, old)):
            raise ValueError(f"MISMATCH {len(lines)} figures of {name} against {there}: {lines[:5]}")

    def produce():
        result = fresh.learn(own, data)
        whole(result)
        return dict(repeats=str(there), same=fresh.plain(result) == fresh.plain(old),
                    processor_seconds=result["processor_seconds"]) if replay else result

    kept = root / "replay" / path(*job).relative_to(root) if replay else path(*job)
    fresh.directory(root / "replay")
    fresh.directory(kept.parent)
    result, new = fresh.keep("series", kept, made_by, own, sha, produce, (lambda result: None) if replay else whole)
    told = f"repeats, to the last digit: {result['same']}" if replay else (
        f"finest {result['finest']} finer {result['fine']} T {result['T']} final {result['final'][1]:.6f} items {result['growth']['alive']}")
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
    parser.add_argument("--replay", action="store_true", help="the recorded arms with their recorded commands, on the first seed")
    parser.add_argument("--workers", type=int, choices=(1, 2, 3, 4), default=3)
    parser.add_argument("--drawers", type=int, nargs="+", choices=sizes, default=sizes)
    parser.add_argument("--worlds", nargs="+", choices=list(settings["worlds"]), default=list(settings["worlds"]))
    parser.add_argument("--arms", nargs="+", choices=list(arms), default=list(arms))
    parser.add_argument("--seeds", type=int, nargs="+", choices=seeds, default=seeds)
    args = parser.parse_args()
    if fresh.git("status", "--porcelain", "--", *inputs):
        parser.error("commit inputs first")
    fresh.commit, made_by = fresh.git("rev-parse", "HEAD"), fresh.program()
    fresh.compiler = subprocess.check_output(["ocamlc", "-version"], text=True).strip()
    own = [job for job in jobs() if job[0] in args.drawers and job[1] in args.seeds and job[2] in args.worlds and job[3] in args.arms]
    if args.replay:
        own = [job for job in own if job[1] == seeds[0] and older(*job)[0]]
    else:
        fresh.queue(sorted({job[:3] for job in own}), args.workers, lambda key: receipts(*key, made_by))
    spent = fresh.queue(own, args.workers, lambda job: work(job, made_by, args.replay))
    print(f"{len(own)} runs whole, {sum(map(bool, spent))} new, {sum(spent)/3600:.2f} core-hours, program {made_by}", flush=True)


if __name__ == "__main__":
    main()
