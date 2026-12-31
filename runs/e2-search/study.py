"""Three ways to search for several items at once, beside the recorded one, at 16, 64 and 256
drawers. This script only runs learners and saves what they print. tables.py makes the tables and
applies the rule of settings.json.

Read structured settings, the E2 pins, JSON records and packed pairs. In an exclusive checkout
write fixed paths in runs/e2-search only, under the rules for files and records at the head of
runs/e2-fresh/study.py, whose functions do the writing. A whole record that does not match its
command, stream or program is refused and never overwritten. One cut short by an interruption
runs again. No path arguments.

The recorded arms are those of runs/e2-centre with centred heads. A form's command is the recorded
one with the words of settings.json. A run at 256 reads the first pulls of the recorded stream. A
replay repeats a recorded arm and keeps a receipt, not a second copy.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess

spec = importlib.util.spec_from_file_location("centre", "runs/e2-centre/study.py")
centre = importlib.util.module_from_spec(spec)
spec.loader.exec_module(centre)
fresh, small, big = centre.fresh, centre.small, centre.big
root = fresh.directory(Path("runs/e2-search"))
settings = json.loads((root / "settings.json").read_text())
seeds, sources, forms = settings["seeds"], tuple(settings["sources"]), settings["forms"]
pulls, long = {int(n): steps for n, steps in settings["pulls"].items()}, settings["long"]
inputs = [*centre.inputs, "runs/e2-centre", *(str(root / p) for p in ("settings.json", "study.py", "rule.py", "regenerate.sh"))]
if (seeds, long) != (centre.seeds, centre.pulls[big]) or pulls != {n: k//2 if n == big else k for n, k in centre.pulls.items()}:
    raise ValueError("MISMATCH seeds or lengths")


def command(n, seed, source, form, steps):
    """The recorded command, with the words of a form added to it or put in the place of others."""
    own, instead = centre.command(n, seed, source, "centred", steps), forms[form].get("instead", {})
    if not set(instead) <= set(own):
        raise ValueError(f"MISMATCH words of {form}")
    return [*(instead.get(word, word) for word in own), *forms[form]["words"]]


def path(n, seed, source, form, steps):
    return root / f"{n}-{seed}" / f"{source}-{form}{'-long' if steps == long else ''}.json"


def saved(n, seed, source, form, steps):
    """The result of a run, or None if there is no whole record."""
    where = path(n, seed, source, form, steps)
    record = fresh.load(where)
    if record is None:
        return None
    if not fresh.matches(record, record["program"], command(n, seed, source, form, steps), record["sha256"]):
        raise ValueError(f"MISMATCH record {where}")
    return record["result"]


def first(data, n, seed, steps):
    """The first pulls of a stream, which must be the recorded one as a whole."""
    if hashlib.sha256(data).hexdigest() != fresh.load(centre.root / f"{n}-{seed}" / "stream.json")["sha256"]:
        raise ValueError(f"MISMATCH stream of {n}-{seed}")
    return data[:(2 if n == big else 1)*(steps + 1)]


def stream(n, seed):
    """The whole of a stream."""
    return subprocess.check_output(centre.generator(n, seed))


def digests(key, made_by, receipt):
    """The SHA-256 and MD5 of the pulls that every run of a phase reads on one stream. They are all
    that a record needs to be checked, so the stream is made once for them. No more than one waits in
    memory for each process."""
    data = stream(*key[:2])
    part = first(data, *key)
    if receipt:
        centre.receipts(root, *key[:2], made_by, data)
    return hashlib.sha256(part).hexdigest(), hashlib.md5(part).hexdigest()


def acceptable(result, md5, steps):
    if (result["failed"], result["head_updates"], result["stream_digest"]) != (None, steps, md5):
        raise ValueError("MISMATCH an unfinished run or another stream")


def jobs(phase, verdict):
    """Every run of a phase as size, seed, source, form and pulls, the longest first. A replay has
    no form."""
    if phase == "replay":
        return [(big, seeds[0], source, None, settings["prefix"]) for source in reversed(sources)] + [
            (n, seed, source, None, pulls[n]) for n in reversed(small) for source in reversed(sources) for seed in seeds]
    if phase == "small":
        return [(n, seed, source, form, pulls[n]) for n in reversed(small) for source in reversed(sources) for form in forms for seed in seeds]
    # A form that has not run on every stream at 16 and 64 is in no verdict. It has neither passed nor failed.
    said = {(source, form): verdict["small"][source][form]["yes"] for source in reversed(sources) for form in forms if form in verdict["small"][source]}
    passed = [arm for arm, yes in said.items() if yes]
    if phase == "large":
        return [(big, seed, source, form, pulls[big]) for source, form in passed for seed in seeds]
    if phase == "diagnosis":
        if passed:
            raise ValueError("MISMATCH a form passed, so there is nothing to diagnose")
        if len(said) < len(sources)*len(forms):
            raise ValueError("MISMATCH a form has not been judged yet")
        return [(big, seeds[0], "first-half", "waiting", pulls[big])]
    return [(big, seed, source, form, long) for source, own in verdict["large"].items() for form, judged in own.items() for seed in judged["open"]]


def work(job, made_by, sha, md5):
    """One run, on the stream with these digests. Only a run that is not there makes it again."""
    n, seed, source, form, steps = job
    name = " ".join(map(str, job))
    if form is None:
        old, there = centre.saved(n, seed, source, "centred"), centre.path(n, seed, source, "centred")
        own, kept = centre.command(n, seed, source, "centred", steps), root / "replay" / f"{n}-{seed}-{source}.json"

        def produce():
            result = fresh.learn(own, first(stream(n, seed), n, seed, steps))
            acceptable(result, md5, steps)
            if not (centre.begins(result, old, steps) if steps < centre.pulls[n] else fresh.plain(result) == fresh.plain(old)):
                raise ValueError(f"MISMATCH replay of {there}")
            return dict(repeats=str(there), pulls=steps, plain=fresh.plain(old), processor_seconds=result["processor_seconds"])

        def valid(result):
            if (result["repeats"], result["pulls"], result["plain"]) != (str(there), steps, fresh.plain(old)):
                raise ValueError(f"MISMATCH receipt of {there}")
    else:
        own, kept = command(*job), path(*job)
        shorter = saved(n, seed, source, form, pulls[n]) if steps == long else None

        def produce():
            return fresh.learn(own, first(stream(n, seed), n, seed, steps))

        def valid(result):
            acceptable(result, md5, steps)
            if shorter is not None and not centre.begins(shorter, result, pulls[n]):
                raise ValueError(f"MISMATCH the shorter run of {name}")

    fresh.directory(kept.parent)
    result, new = fresh.keep("series", kept, made_by, own, sha, produce, valid)
    told = "repeats" if form is None else f"T {result['T']} finer {result['fine']} final {result['final'][1]:.6f} items {result['growth']['alive']}"
    print(name, told, "seconds", round(result["processor_seconds"]), "new" if new else "kept", flush=True)
    return result["processor_seconds"] if new else 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=list(settings["phases"]), required=True)
    parser.add_argument("--workers", type=int, choices=(1, 2, 3, 4), default=3)
    parser.add_argument("--drawers", type=int, nargs="+", choices=(*small, big), default=(*small, big))
    parser.add_argument("--sources", nargs="+", choices=sources, default=sources)
    parser.add_argument("--forms", nargs="+", choices=list(forms), default=list(forms))
    parser.add_argument("--seeds", type=int, nargs="+", choices=seeds, default=seeds)
    args = parser.parse_args()
    judged = args.phase not in ("replay", "small")
    if fresh.git("status", "--porcelain", "--", *inputs, *([str(root / "verdict.json")] if judged else [])):
        parser.error("commit inputs first")
    verdict = json.loads((root / "verdict.json").read_text()) if judged else None
    fresh.commit, made_by = fresh.git("rev-parse", "HEAD"), fresh.program()
    fresh.compiler = subprocess.check_output(["ocamlc", "-version"], text=True).strip()
    own = [job for job in jobs(args.phase, verdict) if job[0] in args.drawers and job[1] in args.seeds and job[2] in args.sources
           and job[3] in (None, *args.forms)]
    keys = sorted({(*job[:2], job[4]) for job in own})
    known = dict(zip(keys, fresh.queue(keys, args.workers, lambda key: digests(key, made_by, args.phase != "replay"))))
    spent = fresh.queue(own, args.workers, lambda job: work(job, made_by, *known[(*job[:2], job[4])]))
    print(f"{len(own)} runs whole, {sum(map(bool, spent))} new, {sum(spent)/3600:.2f} core-hours, program {made_by}", flush=True)


if __name__ == "__main__":
    main()
