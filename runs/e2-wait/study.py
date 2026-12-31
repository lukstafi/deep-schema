"""What does a waiting handle of a sticking drawer lack? The recorded search of runs/e2-search with
other inputs for its creation test, at 64 and 256 drawers. This script only runs learners and
saves what they print. tables.py makes the tables and applies the rule of settings.json.

Read structured settings, the E2 pins, JSON records and packed pairs. In an exclusive checkout
write fixed paths in runs/e2-wait only, under the rules for files and records at the head of
runs/e2-fresh/study.py, whose functions do the writing. A whole record that does not match its
command, stream or program is refused and never overwritten. One cut short by an interruption
runs again. No path arguments.

The first phase makes each recorded stream whole, compares it with its record and keeps the
digests of the parts that the arms read. A run then makes only its own part. The arm `waiting` must
repeat the items and the scored blocks that runs/e2-search recorded for the same pulls.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import platform
import subprocess

spec = importlib.util.spec_from_file_location("search", "runs/e2-search/study.py")
search = importlib.util.module_from_spec(spec)
spec.loader.exec_module(search)
fresh, centre, big = search.fresh, search.centre, search.big
root, sizes = fresh.directory(Path("runs/e2-wait")), (64, big)
settings = json.loads((root / "settings.json").read_text())
seeds, arms = settings["seeds"], settings["arms"]
inputs = [*search.inputs, "runs/e2-search", *(str(root / p) for p in ("settings.json", "study.py", "regenerate.sh"))]
if seeds != search.seeds:
    raise ValueError("MISMATCH seeds")


def pulls(n, arm):
    return arms[arm]["pulls"][str(n)]


def command(n, seed, arm):
    return [*search.command(n, seed, "first-half", "waiting", pulls(n, arm)), *arms[arm]["words"], f"follow={settings['follow']}"]


def width(n):
    return 2 if n == big else 1


def stream(n, seed, steps):
    return subprocess.check_output([fresh.exe, "--generate", str(n), "4", str(seed), str(steps)])


def receipt(key, made_by):
    n, seed = key
    own = centre.generator(n, seed)
    data = subprocess.check_output(own)
    sha = hashlib.sha256(data).hexdigest()
    if sha != fresh.load(centre.root / f"{n}-{seed}" / "stream.json")["sha256"]:
        raise ValueError(f"MISMATCH stream of {n}-{seed}")
    parts = {str(k): hashlib.sha256(data[:width(n)*(k + 1)]).hexdigest() for k in sorted({pulls(n, arm) for arm in arms})}
    fresh.keep("series", fresh.directory(root / f"{n}-{seed}") / "stream.json", made_by, own, sha,
               lambda: dict(command=own, sha256=sha, parts=parts, host=fresh.e2["host_id"], system=platform.system(),
                            machine=platform.machine(), ocaml=fresh.compiler, precision="float64"))


def repeats(result, n, seed, steps):
    """Whether a run did what the recorded one did up to this pull."""
    old = search.saved(n, seed, "first-half", "waiting", search.pulls[n])
    return centre.begins(result, old, steps) and result["growth"]["events"] == [e for e in old["growth"]["events"] if e[0] <= steps]


def work(job, made_by):
    n, seed, arm = job
    steps, own, name = pulls(n, arm), command(*job), " ".join(map(str, job))
    data = stream(n, seed, steps)
    sha = hashlib.sha256(data).hexdigest()
    if sha != fresh.load(root / f"{n}-{seed}" / "stream.json")["result"]["parts"][str(steps)]:
        raise ValueError(f"MISMATCH stream of {name}")

    def valid(result):
        search.acceptable(result, hashlib.md5(data).hexdigest(), steps)
        if arm == "waiting" and not repeats(result, n, seed, steps):
            raise ValueError(f"MISMATCH the recorded run of {name}")

    result, new = fresh.keep("series", root / f"{n}-{seed}" / f"{arm}.json", made_by, own, sha, lambda: fresh.learn(own, data), valid)
    events = result["growth"]["events"]
    print(name, "items", len(events), "last", events[-1][0], "seconds", round(result["processor_seconds"]), "new" if new else "kept", flush=True)
    return result["processor_seconds"] if new else 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=("streams", "runs"), required=True)
    parser.add_argument("--workers", type=int, choices=(1, 2, 3, 4), default=3)
    parser.add_argument("--drawers", type=int, nargs="+", choices=sizes, default=sizes)
    parser.add_argument("--arms", nargs="+", choices=list(arms), default=list(arms))
    parser.add_argument("--seeds", type=int, nargs="+", choices=seeds, default=seeds)
    args = parser.parse_args()
    if fresh.git("status", "--porcelain", "--", *inputs):
        parser.error("commit inputs first")
    fresh.commit, made_by = fresh.git("rev-parse", "HEAD"), fresh.program()
    fresh.compiler = subprocess.check_output(["ocamlc", "-version"], text=True).strip()
    if args.phase == "streams":
        fresh.queue([(n, seed) for n in args.drawers for seed in args.seeds], args.workers, lambda key: receipt(key, made_by))
        print("streams whole, program", made_by)
        return
    own = sorted(((n, seed, arm) for n in args.drawers for arm in args.arms for seed in args.seeds), key=lambda job: -job[0]*pulls(job[0], job[2]))
    spent = fresh.queue(own, args.workers, lambda job: work(job, made_by))
    print(f"{len(own)} runs whole, {sum(map(bool, spent))} new, {sum(spent)/3600:.2f} core-hours, program {made_by}", flush=True)


if __name__ == "__main__":
    main()
