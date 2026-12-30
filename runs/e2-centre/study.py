"""Centred heads beside today's, at 16, 64 and 256 drawers: exact beliefs, handed items and found
items, and at 16 and 64 the two trained cells. This script only runs learners and saves what they print. tables.py makes the tables.

Read structured settings, the E2 pins, JSON records and packed pairs. In an exclusive checkout
write fixed paths in runs/e2-centre only, under the rules for files and records at the head of
runs/e2-fresh/study.py, whose functions do the writing. A whole record that does not match its
command, stream or program is refused and never overwritten. One cut short by an interruption
runs again. No path arguments.

The records with today's step are those of runs/e2-look, runs/e2-fresh/trial and
runs/e2-copies/trial. For a cell at 64 drawers there is one whole record, in runs/e2/development.
What the cells add is in the folder cells, since another build of the program ran them. A replay repeats one of them and keeps a receipt, not a second copy. At 256
drawers, and for the GRU at 64, it repeats the first pulls alone and is held against the blocks that
end there.
"""
import argparse
import csv
import hashlib
import importlib.util
import json
from math import exp, log, prod, sqrt
from pathlib import Path
import platform
from statistics import mean, median, stdev
import subprocess

spec = importlib.util.spec_from_file_location("fresh", "runs/e2-fresh/study.py")
fresh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fresh)
root = fresh.directory(Path("runs/e2-centre"))
settings = json.loads((root / "settings.json").read_text())
look = json.loads(Path("runs/e2-look/settings.json").read_text())
copies = json.loads(Path("runs/e2-copies/settings.json").read_text())["added"]["first"]
arrives = fresh.found.runpy.run_path("runs/e2-heads/check.py")["arrives"]
small, big, sources, cells = (16, 64), 256, tuple(settings["sources"]), tuple(settings["cells"])
rules, seeds, block = settings["rules"], settings["seeds"], 10000
pulls = {int(n): steps for n, steps in settings["pulls"].items()}
exe = str(fresh.exe)
inputs = [*fresh.inputs, "runs/e2-look", "runs/e2-fresh/trial", "runs/e2-copies/trial", "runs/e2-copies/settings.json",
          "runs/e2-heads/check.py",
          "runs/e2/development", "runs/e2-fresh/seeds.csv", *(str(root / p) for p in ("settings.json", "study.py", "regenerate.sh"))]
if (seeds, pulls) != ([20031, 20032, 20033], {16: 65536*16, 64: 65536*64, big: 4*65536*big}) or look["pulls"] != pulls[big]:
    raise ValueError("MISMATCH seeds or lengths")


def pin(n):
    lines = (line.split("#")[0].partition("=") for line in Path("reference/expected.txt").read_text().splitlines())
    return next(fresh.found.climb.Fraction(v.strip()) for k, _, v in lines if k.strip() == f"workshop.threshold.{n}.pinned")


def command(n, seed, source, step, steps=None):
    """The command of the recorded arm. A centred one has one word more."""
    base = {"first-half": "found-half"}.get(source, source)
    words = (look["commands"][base] if n == big else fresh.settings["commands"][str(n)][base]).split()
    return [exe, str(n), "4", str(seed), str(steps or pulls[n]), *words, *([copies] if source == "first-half" else []),
            *([settings["added"][step]] if step != "today" else [])]


def generator(n, seed):
    return [exe, "--generate", str(n), "4", str(seed), str(pulls[n])]


def home(source):
    return root / "cells" if source in cells else root


def path(n, seed, source, step):
    """Where the record of a run is. Those with today's step are in the studies before. Found items
    never ran with it at 256, and the cells at 64 only on the first seed."""
    if source in cells and step == "today" and n == 64:
        if seed == seeds[0]:
            own = fresh.e2["config"]["selected"]["64"][source]
            return Path(f"runs/e2/development/64-4-{seed}/q1-{source}-fixed-visits-pair-{own}.json")
        return home(source) / f"{n}-{seed}" / f"{source}-{step}.json"
    if step == "today":
        if n == big:
            return Path(f"runs/e2-look/{seed}/{source}.json")
        return Path(f"runs/e2-{'copies' if source == 'first-half' else 'fresh'}/trial/{n}-{seed}/{source}.json")
    return home(source) / f"{n}-{seed}" / f"{source}-{step}.json"


def saved(n, seed, source, step):
    """The result of a run, or None if there is no whole record. Its command must be the right one."""
    record = fresh.load(path(n, seed, source, step))
    if record is None:
        return None
    own = command(n, seed, source, step)
    # The records of runs/e2 name no program and no digest of the stream but the learner's own.
    whole = (fresh.matches(record, record["program"], own, record["sha256"]) if "program" in record else
             (record["command"], record["checksum"]) == (own, fresh.checksum(record["result"])))
    if not whole or record["result"]["failed"] is not None:
        raise ValueError(f"MISMATCH record {path(n, seed, source, step)}")
    return record["result"]


def all_saved(n, source, step):
    out = [saved(n, seed, source, step) for seed in seeds]
    if None in out:
        raise ValueError(f"MISMATCH {source} with the {step} step has not run on every seed at {n}")
    return out


def doubling(r):
    return [b for b in r["blocks"] if b[0] % 1000 == 0 and (b[0]//1000).bit_count() == 1]


def made_by_this(source, made_by):
    """Refuse to go on from centred records of another program."""
    for seed in seeds:
        record = fresh.load(path(big, seed, source, "centred"))
        if record is not None and record["program"] != made_by:
            raise ValueError(f"MISMATCH program of {path(big, seed, source, 'centred')}")


def exact_beliefs():
    """The first rule of settings.json."""
    rule, today, new = rules["exact"], *(all_saved(big, "oracle", step) for step in ("today", "centred"))
    below = [all(b[1] < pin(big) for b in doubling(r) if b[0] >= rule["from"]) for r in new]
    ratio = mean(r["final"][1] for r in new)/mean(r["final"][1] for r in today)
    return dict(yes=all(below) and ratio <= rule["final_ratio"], no=ratio > rule["final_ratio"], below=below, final_ratio=ratio)


def handed_items():
    times = [r["T"] for r in all_saved(big, "supplied", "centred")]
    return dict(yes=2*sum(t is not None for t in times) > len(times), arrivals=times)


def no_worse():
    """The third rule, for each size and source."""
    rule, out = rules["no_worse"], {}
    for n in small:
        for source in rule["sources"]:
            today, new = (all_saved(n, source, step) for step in ("today", "centred"))
            own = {}
            for grid in ("T", "fine"):
                old_times, times = ([r[grid] for r in runs if r[grid] is not None] for runs in (today, new))
                own[grid] = dict(today=len(old_times), centred=len(times), today_median=median(old_times) if old_times else None,
                                 centred_median=median(times) if times else None)
            for name, of in (("final", lambda r: r["final"][1]), ("second_half", lambda r: r["selection"])):
                own[name] = prod(of(b)/of(a) for a, b in zip(today, new))**(1/len(seeds))
            own["yes"] = all(own[name] <= rule["ratio"] for name in ("final", "second_half")) and all(
                own[g]["centred"] >= own[g]["today"] and (not own[g]["today"] or own[g]["centred_median"] <= own[g]["today_median"])
                for g in ("T", "fine"))
            out[f"{n} {source}"] = own
    return dict(yes=all(own["yes"] for own in out.values()), arms=out)


def chance(n, source):
    """The factor by which two sets of three streams may differ by chance. See settings.json."""
    with open("runs/e2-fresh/seeds.csv", newline="") as f:
        errors = [log(float(r["second_half"])) for r in csv.DictReader(f) if (r["drawers"], r["arm"]) == (str(n), source)]
    if len(errors) != 30:
        raise ValueError("MISMATCH the fresh streams")
    return exp(2*stdev(errors)*sqrt(2/len(seeds)))


def trained_cells():
    """The rule for the cells, for each size and cell, and what an arrival at 64 means."""
    out = {}
    for n in small:
        for source in cells:
            today, new = (all_saved(n, source, step) for step in ("today", "centred"))
            half = [b["selection"]/a["selection"] for a, b in zip(today, new)]
            final = [b["final"][1]/a["final"][1] for a, b in zip(today, new)]
            ratio, last = (prod(own)**(1/len(own)) for own in (half, final))
            by_chance = chance(n, source)
            factor = max(rules["cells"]["factor"], by_chance)
            times = {step: [r["T"] for r in runs] for step, runs in (("today", today), ("centred", new))}
            came = {step: sum(t is not None for t in own) for step, own in times.items()}
            gain = ratio*factor <= 1 and max(half) < 1 and last < 1 and came["centred"] >= came["today"]
            loss = ratio >= factor and min(half) > 1 and last > 1
            own = dict(says="gain" if gain else "loss" if loss else "no clear difference", second_half=ratio, final=last, factor=factor,
                       chance=by_chance, by_seed=half, arrivals=times)
            if n == 64:
                there = [t for t in times["centred"] if t is not None]
                own["arrival"], own["within_twice"] = ("none", "one", "most", "most")[len(there)], None
                if len(there) > 1:
                    # As in the fresh series, this is asked only where most handed items arrive.
                    handed = [r["T"] for r in all_saved(n, "supplied", "centred") if r["T"] is not None]
                    own["within_twice"] = median(there) <= 2*median(handed) if len(handed) > 1 else None
                own["over_target"] = [r["final"][1]/float(pin(n)) for r in new]
            out[f"{n} {source}"] = own
    return out


def made(r):
    """All that a learner did to its items. The heads have no part in it. An item's error is told
    for each scored block."""
    return dict(items=r.get("items"), growth=r["growth"], removals=r.get("removals"), silenced=r.get("silenced_by_host"),
                errors=[[b[0], b[7]] for b in (*r["blocks"], r["final"])])


def jobs(phase):
    """Every run of a phase as size, seed, source and step, the longest first."""
    if phase == "replay":
        return [(big, seeds[0], source, "today") for source in ("supplied", "oracle")] + [
            (n, seed, source, "today") for n in reversed(small) for source in reversed(sources) for seed in seeds]
    if phase == "small":
        return [(n, seed, source, "centred") for n in reversed(small) for source in reversed(sources) for seed in seeds]
    if phase == "cells":
        return [(n, seed, source, "centred") for n in reversed(small) for source in reversed(cells) for seed in seeds]
    if phase == "cells-today":
        return [(64, seed, source, "today") for source in reversed(cells) for seed in seeds[1:]]
    if phase == "cells-replay":
        return [(64, seeds[0], source, "today") for source in cells] + [(16, seed, source, "today") for source in reversed(cells) for seed in seeds]
    own = {"exact": ["oracle"], "handed": ["supplied"], "found": ["first-half", "found-wide"]}[phase]
    return [(big, seed, source, "centred") for source in own for seed in seeds]


def repeated(n, source):
    """The number of pulls that a replay covers."""
    return settings["prefix"] if n == big else settings["cells_prefix"] if (n, source) == (64, "gru") else pulls[n]


def begins(result, old, steps):
    """Whether a run of so many pulls came to its end and did what the longer one did in every
    block that fits, those after an admission or a look included."""
    return (result["failed"], result["head_updates"]) == (None, steps) and all(
        result.get(k) == (None if k not in old else [b for b in old[k] if b[0] + block <= steps]) for k in ("blocks", "after"))


def acceptable(name, result, n, digest, old):
    """Refuse a new run that is of another stream, did not finish or changed the items."""
    if result["stream_digest"] != digest:
        raise ValueError(f"MISMATCH stream digest {name}")
    if (result["failed"], result["head_updates"]) != (None, pulls[n]):
        raise ValueError(f"MISMATCH an unfinished run {name}")
    if old is not None and made(old) != made(result):
        raise ValueError(f"MISMATCH items under the two steps {name}")


def work(phase, job, made_by):
    """One run. The stream is made again for each, so that no more than one waits in memory
    for each process."""
    n, seed, source, step = job
    data = subprocess.check_output(generator(n, seed))
    if len(data) != (2 if n == big else 1)*(pulls[n] + 1):
        raise ValueError("MISMATCH length")
    sha, own, name = hashlib.sha256(data).hexdigest(), command(*job), " ".join(map(str, job))
    old = saved(n, seed, source, "today")
    if old is not None and old["stream_digest"] != hashlib.md5(data).hexdigest():
        raise ValueError(f"MISMATCH stream digest {name}")
    if phase in ("replay", "cells-replay"):
        there, steps = path(*job), repeated(n, source)
        own, data = command(*job, steps), data[:len(data)//(pulls[n] + 1)*(steps + 1)]
        sha = hashlib.sha256(data).hexdigest()

        def produce():
            result = fresh.learn(own, data)
            if not (begins(result, old, steps) if steps < pulls[n] else fresh.plain(result) == fresh.plain(old)):
                raise ValueError(f"MISMATCH replay of {there}")
            return dict(repeats=str(there), pulls=steps, plain=fresh.plain(old), processor_seconds=result["processor_seconds"])

        def valid(result):
            if (result["repeats"], result["pulls"], result["plain"]) != (str(there), steps, fresh.plain(old)):
                raise ValueError(f"MISMATCH receipt of {there}")

        kept = home(source) / "replay" / f"{n}-{seed}-{source}.json"
    else:
        def produce():
            return fresh.learn(own, data)

        def valid(result):
            acceptable(name, result, n, hashlib.md5(data).hexdigest(), old)

        kept = path(*job)
    fresh.directory(kept.parent)
    result, new = fresh.keep("series", kept, made_by, own, sha, produce, valid)
    told = f"T {result['T']} finer {result['fine']} final {result['final'][1]:.6f}" if "replay" not in phase else "repeats"
    print(name, told, "seconds", round(result["processor_seconds"]), "new" if new else "kept", flush=True)
    return result["processor_seconds"] if new else 0


def receipts(where, n, seed, made_by):
    """The generator, digest and machine of a stream, once for a study."""
    data = subprocess.check_output(generator(n, seed))
    sha = hashlib.sha256(data).hexdigest()
    folder = fresh.directory(where / f"{n}-{seed}")
    fresh.keep("series", folder / "stream.json", made_by, generator(n, seed), sha,
               lambda: dict(command=generator(n, seed), sha256=sha, host=fresh.e2["host_id"], system=platform.system(),
                            machine=platform.machine(), ocaml=fresh.compiler, precision="float64"))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=list(settings["phases"]), required=True)
    parser.add_argument("--workers", type=int, choices=(1, 2, 3), default=3)
    parser.add_argument("--drawers", type=int, nargs="+", choices=(*small, big), default=(*small, big))
    parser.add_argument("--sources", nargs="+", choices=(*sources, *cells), default=(*sources, *cells))
    parser.add_argument("--seeds", type=int, nargs="+", choices=seeds, default=seeds)
    args = parser.parse_args()
    if fresh.git("status", "--porcelain", "--", *inputs):
        parser.error("commit inputs first")
    fresh.commit, made_by = fresh.git("rev-parse", "HEAD"), fresh.program()
    for source in {"handed": ["oracle"], "found": ["oracle", "supplied"]}.get(args.phase, []):
        made_by_this(source, made_by)
    if args.phase in ("handed", "found") and not exact_beliefs()["yes"]:
        parser.error("exact beliefs do not meet their rule, so the study stops here")
    if args.phase == "found" and not handed_items()["yes"]:
        parser.error("the handed items miss on most seeds, so the study stops here")
    fresh.compiler = subprocess.check_output(["ocamlc", "-version"], text=True).strip()
    own = [job for job in jobs(args.phase) if job[0] in args.drawers and job[1] in args.seeds and job[2] in args.sources]
    where = fresh.directory(home(cells[0]) if args.phase.startswith("cells") else root)
    if "replay" not in args.phase:
        fresh.queue(sorted({job[:2] for job in own}), args.workers, lambda key: receipts(where, *key, made_by))
    spent = fresh.queue(own, args.workers, lambda job: work(args.phase, job, made_by))
    print(f"{len(own)} runs whole, {sum(map(bool, spent))} new, {sum(spent)/3600:.2f} core-hours, program {made_by}", flush=True)


if __name__ == "__main__":
    main()
