"""Plant one wrong pull at an item's first look and let the learner go on, with and without the
removal of items by their own look. This script only runs learners and saves what they print, cut
to what the tables read. tables.py makes the tables.

Read structured settings, JSON records and packed pairs. In an exclusive checkout write fixed
paths in runs/e2-wrong only, under the rules for files and records at the head of
runs/e2-fresh/study.py, whose functions do the writing. A whole record that does not match its
command, stream or program is refused and never overwritten. One cut short by an interruption
runs again. No path arguments.

The runs without a mistake come first, because the cases are drawn from them. They must repeat
runs/e2-centre on the development seeds and have the items of runs/e2-copies on the others.

The records of the series were cut before the scalars below were kept. --costs repeats every run
without a mistake, and on the first development seed the first run of each group, and saves them
in costs. Each must print what the run in the series printed, by the checksum of its whole output.
"""
import argparse
from collections import defaultdict
import hashlib
import importlib.util
import json
from pathlib import Path
import platform
import subprocess

spec = importlib.util.spec_from_file_location("fresh", "runs/e2-fresh/study.py")
fresh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fresh)
root = fresh.directory(Path("runs/e2-wrong"))
settings = json.loads((root / "settings.json").read_text())
arms, sizes, exe = tuple(settings["arms"]), (16, 64), str(fresh.exe)
# What a run took: updates, weights, throughput and memory.
scalars = ("head_updates", "source_updates", "test_fits", "head_weights", "head_reserved", "head_auxiliary", "source_weights", "source_reserved",
           "source_auxiliary", "test_weights", "test_initial", "selection_samples", "processor_seconds", "steps_per_second", "peak_heap_bytes")
sets = {seed: name for name, seeds in settings["seeds"].items() for seed in seeds}
inputs = [*fresh.inputs, "runs/e2-centre", "runs/e2-copies/series", *(str(root / p) for p in ("settings.json", "study.py", "regenerate.sh"))]


def streams():
    return [(n, seed) for n in sizes for seed, name in sets.items() if name in settings["streams"][str(n)]]


def command(n, seed, arm, case=None):
    own = [*settings["commands"][str(n)].split(), *settings["arms"][arm]["words"].split()]
    wrong = [] if case is None else ["wrong=" + ",".join(f"{m['host']}@{m['born']}:{m['pull']}" for m in case)]
    return [exe, str(n), "4", str(seed), str(65536*n), *own, *wrong]


def check_commands():
    """The learner of runs/e2-centre, whose words come from runs/e2-fresh, without after=10."""
    for n in sizes:
        old = [w for w in fresh.settings["commands"][str(n)]["found-half"].split() if w != "after=10"]
        if settings["commands"][str(n)].split() != [*old, "copies=first", "step=centred"]:
            raise ValueError(f"MISMATCH command at {n}")


def part(n, handle):
    """The place of a handle's drawer or group in the output, and its kind."""
    drawer = handle // 2
    if drawer < n//2:
        return drawer // 4, "convention"
    return n//8 + drawer - n//2, "sticking" if drawer < 3*n//4 else "coin"


def order(*key):
    return hashlib.sha256(" ".join(map(str, key)).encode()).hexdigest()


def possible(n, plain):
    """Every mistake that can matter in a run without one: an item, by its handle, admission and
    look, and a handle of a cause that has no looked item then."""
    items = sorted(plain["items"], key=lambda v: v["looked"])
    serves = {part(n, v["host"])[0]: v for v in items}
    if len(serves) != len(items) or len(items) != 3*n//8 or any(v["selected"] != v["true"] for v in items):
        raise ValueError("MISMATCH a run without a mistake has one right item for each cause")
    gone = {(host, born): at for at, host, born, _ in plain["removals"]}
    alive = [(host, born, gone.get((host, born), float("inf"))) for born, host, *_ in plain["growth"]["events"]]
    out = []
    for v in items:
        for w in items:
            if v["looked"] < w["looked"]:
                for pull in w["true"]:
                    out.append(dict(host=v["host"], born=v["born"], looked=v["looked"], pull=pull, kind=part(n, pull)[1],
                                    serving=pull == w["host"], base=w["looked"],
                                    watched=any(h == pull and born <= v["looked"] < end for h, born, end in alive)))
    return out


def group(m):
    return f"{m['kind']} " + (f"serving {'watched' if m['watched'] else 'free'}" if m["serving"] else "other")


def cases(n, seed, plain):
    """The mistakes of a stream, each a run of its own."""
    every, name = possible(n, plain), sets[seed]
    own = settings["draw"][f"{name} {n}"]
    if name == "replayed":
        return [m for m in every if m["serving"]]
    if n == 16:
        return every
    groups = defaultdict(list)
    for m in sorted(every, key=lambda m: order(n, seed, m["host"], m["pull"])):
        groups[group(m)].append(m)
    return [m for g, count in own.items() for m in groups[g][:count]]


def two(n, seed, plain):
    """Two items that each name one handle of the same sticking drawer."""
    if sets[seed] != "development":
        return None
    items = sorted(plain["items"], key=lambda v: v["looked"])
    found = [(order(n, seed, a["host"], b["host"], pulls[0]), [
                dict(host=v["host"], born=v["born"], looked=v["looked"], pull=pull) for v, pull in zip((a, b), pulls)])
             for a, b in zip(items, items[1:]) if b["born"] <= a["looked"]
             for w in items if w["born"] > b["looked"] and part(n, w["host"])[1] == "sticking"
             for pulls in (w["true"], w["true"][::-1])]
    return min(found, key=lambda x: x[0])[1]


def path(n, seed, arm, case=None, costs=False):
    name = "plain" if case is None else "-".join(f"{m['host']}x{m['pull']}" for m in case)
    return root / ("costs" if costs else "") / f"{n}-{seed}" / f"{arm}-{name}.json"


def sample():
    """The runs that --costs repeats."""
    out = [(n, seed, arm, None) for n, seed in streams() for arm in arms]
    for n in sizes:
        seed, groups = settings["seeds"]["development"][0], {}
        for case in planted(n, seed):
            groups.setdefault(group(case[0]) if len(case) == 1 else "two", case)
        out += [(n, seed, arm, case) for case in groups.values() for arm in arms]
    return out


def cut(result, n, case=None):
    """What the tables read. whole is the checksum of all that the run printed but the machine's
    times and names. A block keeps its step, the overall error and those of the causes named here:
    first those of the items that err, then that of the pull they name. Without a mistake it keeps
    them all."""
    parts = None if case is None else [*(part(n, m["host"])[0] for m in case), part(n, case[-1]["pull"])[0]]

    def block(b):
        return [b[0], b[1], b[6] if parts is None else [b[6][i] for i in parts]]
    keep = ("stream_digest", "failed", "T", "fine", "selection", "removals", "silenced_by_host", "wrong", *scalars)
    items = [{k: v[k] for k in ("host", "born", "looked", "true", "selected") if k in v} for v in result["items"]]
    return dict({k: result[k] for k in keep if k in result}, whole=fresh.plain(result), growth=dict(events=result["growth"]["events"]), items=items,
                blocks=[block(b) for b in result["blocks"]], final=block(result["final"]))


def repeats(n, seed, arm, result):
    """A run without a mistake must be the recorded one where there is one."""
    def made(r):
        return [r[k] for k in ("items", "growth", "removals", "silenced_by_host")]
    if sets[seed] == "development" and arm == "kept":
        old = fresh.load(Path(f"runs/e2-centre/{n}-{seed}/first-half-centred.json"))["result"]
        ok = fresh.plain({k: v for k, v in old.items() if k != "after"}) == fresh.plain(result)
    else:
        folder = f"runs/e2-centre/{n}-{seed}/first-half-centred" if sets[seed] == "development" else f"runs/e2-copies/series/{n}-{seed}/first-half"
        ok = made(fresh.load(Path(f"{folder}.json"))["result"]) == made(result)
    if not ok:
        raise ValueError(f"MISMATCH the recorded run of {n} {seed} {arm}")


def work(job, made_by, costs=False):
    """One run. The stream is made again for each, so that no more than one waits in memory for
    each process."""
    n, seed, arm, case = job
    own, name = command(*job), path(*job, costs)
    data = subprocess.check_output(fresh.generator(n, seed))
    sha, md5 = hashlib.sha256(data).hexdigest(), hashlib.md5(data).hexdigest()

    def produce():
        result = fresh.learn(own, data)
        if case is None:
            repeats(n, seed, arm, result)
        return cut(result, n, case)

    def valid(result):
        made = None if case is None else [[m["host"], m["born"], m["pull"], m["looked"]] for m in case]
        if len(data) != 65536*n + 1 or result["stream_digest"] != md5 or result["failed"] is not None or result.get("wrong") != made:
            raise ValueError(f"MISMATCH an unfinished run, another stream or another mistake {name}")
        if costs and result["whole"] != fresh.load(path(*job))["result"]["whole"]:
            raise ValueError(f"MISMATCH {name} is not the run of the series")

    fresh.directory(name.parent.parent)
    fresh.directory(name.parent)
    result, new = fresh.keep("series", name, made_by, own, sha, produce, valid)
    print(name, "finer", result["fine"], "final", round(result["final"][1], 6), "seconds", round(result["processor_seconds"]), "new" if new else "kept", flush=True)
    return result["processor_seconds"] if new else 0


def receipt(n, seed, made_by):
    """The generator, digest and machine of a stream, once for the study."""
    own = fresh.generator(n, seed)
    sha = hashlib.sha256(subprocess.check_output(own)).hexdigest()
    fresh.keep("series", fresh.directory(root / f"{n}-{seed}") / "stream.json", made_by, own, sha,
               lambda: dict(command=own, sha256=sha, host=fresh.e2["host_id"], system=platform.system(),
                            machine=platform.machine(), ocaml=fresh.compiler, precision="float64"))


def plain_run(n, seed, arm="kept"):
    record = fresh.load(path(n, seed, arm))
    if record is None or not fresh.matches(record, record["program"], command(n, seed, arm), record["sha256"]):
        raise ValueError(f"MISMATCH the run without a mistake of {n} {seed} {arm}")
    return record["result"]


def planted(n, seed):
    """The cases of a stream, for both arms alike."""
    plain = plain_run(n, seed)
    both = two(n, seed, plain)
    return [[m] for m in cases(n, seed, plain)] + ([both] if both else [])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, choices=(1, 2), default=2)
    parser.add_argument("--drawers", type=int, nargs="+", choices=sizes, default=sizes)
    parser.add_argument("--seeds", type=int, nargs="+", choices=list(sets), default=list(sets))
    parser.add_argument("--plain", action="store_true", help="only the runs without a mistake")
    parser.add_argument("--costs", action="store_true", help="only the runs that measure what a run takes")
    args = parser.parse_args()
    check_commands()
    if fresh.git("status", "--porcelain", "--", *inputs):
        parser.error("commit inputs first")
    fresh.commit, made_by = fresh.git("rev-parse", "HEAD"), fresh.program()
    fresh.compiler = subprocess.check_output(["ocamlc", "-version"], text=True).strip()
    if args.costs:
        spent = fresh.queue([job for job in sample() if job[0] in args.drawers and job[1] in args.seeds], args.workers, lambda job: work(job, made_by, True))
        print(f"{len(spent)} runs repeat, {sum(spent)/3600:.2f} core-hours, program {made_by}", flush=True)
        return
    own = [key for key in streams() if key[0] in args.drawers and key[1] in args.seeds]
    fresh.queue(own, args.workers, lambda key: receipt(*key, made_by))
    spent = fresh.queue([(*key, arm, None) for key in own for arm in arms], args.workers, lambda job: work(job, made_by))
    if not args.plain:
        jobs = [(*key, arm, case) for key in own for case in planted(*key) for arm in arms]
        spent += fresh.queue(jobs, args.workers, lambda job: work(job, made_by))
    print(f"{len(spent)} runs whole, {sum(map(bool, spent))} new, {sum(spent)/3600:.2f} core-hours, program {made_by}", flush=True)


if __name__ == "__main__":
    main()
