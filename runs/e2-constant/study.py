"""Does the learner end up better with a constant input to its creation test? The learner
first-half-waiting of runs/e2-search with each of two forms of that input, at 16, 64 and 256
drawers to the usual length. This script only runs learners and saves what they print. tables.py
makes the tables and applies the rule of settings.json.

Read structured settings, the E2 pins, JSON records and packed pairs. In a clean and exclusive
checkout write fixed paths in runs/e2-constant only, under the rules for files and records at the
head of runs/e2-fresh/study.py, whose functions do the writing. A whole record that does not match
its command, stream or program is refused and never overwritten. One cut short by an interruption
runs again. No path arguments.

A form's command is the recorded one with one word more. A run at 256 reads the first pulls of the
recorded stream. A replay repeats a recorded run and keeps a receipt, not a second copy.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess

spec = importlib.util.spec_from_file_location("search", "runs/e2-search/study.py")
search = importlib.util.module_from_spec(spec)
spec.loader.exec_module(search)
fresh, centre, small, big = search.fresh, search.centre, search.small, search.big
root = fresh.directory(Path("runs/e2-constant"))
settings = json.loads((root / "settings.json").read_text())
seeds, forms, pulls = settings["seeds"], settings["forms"], {int(n): steps for n, steps in settings["pulls"].items()}
recorded = "first-half", "waiting"
if seeds != search.seeds or pulls != {n: 65536*n for n in (*small, big)}:
    raise ValueError("MISMATCH seeds or lengths")


def command(n, seed, form):
    """The recorded command at the usual length, with the word of a form if there is one."""
    return [*search.command(n, seed, *recorded, pulls[n]), *(forms[form]["words"] if form else [])]


def path(n, seed, form):
    return root / f"{n}-{seed}" / f"{form}.json" if form else root / "replay" / f"{n}-{seed}.json"


def saved(n, seed, form):
    """The result of a run, or None if there is no whole record."""
    record = fresh.load(path(n, seed, form))
    if record is None:
        return None
    if not fresh.matches(record, record["program"], command(n, seed, form), record["sha256"]):
        raise ValueError(f"MISMATCH record {path(n, seed, form)}")
    return record["result"]


def jobs(phase):
    """Every run of a phase as size, seed and form, the longest first. A replay has no form."""
    if phase == "replay":
        return [(n, seed, None) for n in reversed(small) for seed in seeds]
    return [(n, seed, form) for n in (big, *reversed(small)) for form in forms for seed in seeds]


def work(job, made_by):
    n, seed, form = job
    own, data = command(*job), search.first(search.stream(n, seed), n, seed, pulls[n])
    sha, md5 = hashlib.sha256(data).hexdigest(), hashlib.md5(data).hexdigest()
    if form is None:
        there, old = search.path(n, seed, *recorded, pulls[n]), search.saved(n, seed, *recorded, pulls[n])
        same = dict(repeats=str(there), plain=fresh.plain(old))

        def produce():
            result = fresh.learn(own, data)
            if fresh.plain(result) != same["plain"]:
                raise ValueError(f"MISMATCH replay of {there}")
            return dict(same, host=fresh.e2["host_id"], processor_seconds=result["processor_seconds"])

        def valid(result):
            if {k: result[k] for k in same} != same:
                raise ValueError(f"MISMATCH receipt of {there}")
    else:
        def produce():
            return fresh.learn(own, data)

        def valid(result):
            search.acceptable(result, md5, pulls[n])

    fresh.directory(path(*job).parent)
    result, new = fresh.keep("series", path(*job), made_by, own, sha, produce, valid)
    told = f"finer {result['fine']} final {result['final'][1]:.6f} items {result['growth']['alive']}" if form else "repeats"
    print(*job, told, "seconds", round(result["processor_seconds"]), "new" if new else "kept", flush=True)
    return result["processor_seconds"] if new else 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=list(settings["phases"]), required=True)
    parser.add_argument("--workers", type=int, choices=(1, 2, 3, 4), default=3)
    parser.add_argument("--drawers", type=int, nargs="+", choices=(*small, big), default=(*small, big))
    parser.add_argument("--forms", nargs="+", choices=list(forms), default=list(forms))
    parser.add_argument("--seeds", type=int, nargs="+", choices=seeds, default=seeds)
    args = parser.parse_args()
    if fresh.git("status", "--porcelain"):
        parser.error("commit everything first, the records of the last piece too")
    fresh.commit, made_by = fresh.git("rev-parse", "HEAD"), fresh.program()
    fresh.compiler = subprocess.check_output(["ocamlc", "-version"], text=True).strip()
    own = [job for job in jobs(args.phase) if job[0] in args.drawers and job[1] in args.seeds and job[2] in (None, *args.forms)]
    if args.phase == "runs":
        fresh.queue(sorted({job[:2] for job in own}), args.workers, lambda key: centre.receipts(root, *key, made_by))
    spent = fresh.queue(own, args.workers, lambda job: work(job, made_by))
    print(f"{len(own)} runs whole, {sum(map(bool, spent))} new, {sum(spent)/3600:.2f} core-hours, program {made_by}", flush=True)


if __name__ == "__main__":
    main()
