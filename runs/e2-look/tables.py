"""Write the tables of the look at 256 drawers from its records. No learner runs.

Read the fixed records of runs/e2-look and, for 16 and 64 drawers, those of the same seeds in
runs/e2-fresh/trial. Make each stream again and refuse one whose digest differs. Write fixed
paths in runs/e2-look only, under the rules at the head of look.py. Nothing is written unless
every run that belongs to a table is there, whole, with the command that its settings give it.

lengths.csv says what each run would have shown had it stopped earlier. A run never looks at its
own length while it learns, so a longer one starts with the shorter one. gaps.csv and the
examples in items.csv come from replay.py, which learns every item again and refuses any that
differs from the learner's record. decay.csv sets how fast the heads' error fell beside what
their step alone allows. At 256 drawers the found arms are here only if the handed items arrive,
as settings.json says.
"""
from concurrent.futures import ProcessPoolExecutor
import csv
import hashlib
from math import log
from statistics import mean
import subprocess

import look
import replay

fresh, found = look.fresh, look.fresh.found
arrives = found.runpy.run_path("runs/e2-heads/check.py")["arrives"]
block, kinds, item_arms = replay.block, ("convention", "sticking", "coin"), ("supplied", "found-half", "found-wide")
sizes = (16, 64, look.n)
pin = {n: found.climb.Fraction(p) for n, p in look.pins().items()}


def lengths(n):
    """The usual length, and its double and fourfold at 256 drawers."""
    return [65536*n*k for k in ((1, 2, 4) if n == look.n else (1,))]


def jobs():
    return [(n, seed) for n in reversed(sizes) for seed in look.seeds()]


def arms(n):
    return look.arms if n != look.n or look.ready() else tuple(a for a in look.arms if a in look.settings["phases"]["first"])


def runs(n, seed):
    """Every arm of one stream as a whole record with the right command, and the stream."""
    here = n == look.n
    folder = look.folder(seed) if here else fresh.folder("trial", n, seed)
    generator = look.generator(seed) if here else fresh.generator(n, seed)
    data = subprocess.check_output(generator)
    sha, out, programs = hashlib.sha256(data).hexdigest(), {}, set()
    for arm in ("stream", *arms(n)):
        command = generator if arm == "stream" else look.command(seed, arm) if here else fresh.command(n, seed, arm)
        record = fresh.load(folder / f"{arm}.json")
        if record is None or not fresh.matches(record, record["program"], command, sha):
            raise ValueError(f"MISMATCH record {folder}/{arm}")
        programs.add(record["program"])
        out[arm] = record["result"]
    if len(programs) != 1:
        raise ValueError("MISMATCH programs")
    out.pop("stream")
    if any(r["failed"] is not None for r in out.values()):
        raise ValueError(f"MISMATCH a run of {folder} failed")
    return out, replay.pulls(n, data)


def by_kind(n, b):
    parts = [kind for kind, _ in found.layout["layout"](n, 4)]
    return {kind: mean(d for d, k in zip(b[6], parts, strict=True) if k == kind) for kind in kinds}


def grown(n, items, end):
    """Items, copies and causes by a step, and when the last cause got its first item and its
    first item that has looked."""
    own = [v for v in items if v["admitted"] <= end]
    of = {part: kind for part, (kind, _) in enumerate(found.layout["layout"](n, 4)) if kind != "coin"}
    first = {p: min((v["admitted"] for v in own if v["part"] == p), default=None) for p in of}
    looked = {p: min((v["looked"] for v in own if v["part"] == p and v["looked"] is not None and v["looked"] <= end), default=None) for p in of}
    steps = sorted({v["admitted"] for v in own} - {0})
    out = dict(items=len(own), coin_items=sum(v["kind"] == "coin" for v in own))
    for kind in kinds[:2]:
        out[f"{kind}_copies"] = sum(v["copy"] for v in own if v["kind"] == kind)
        out[f"{kind}_covered"] = sum(first[p] is not None for p in of if of[p] == kind)
    out.update(missed=sum(v is None for v in first.values()), not_ready=sum(v is None for v in looked.values()),
               all_covered_at=None if None in first.values() else max(first.values()),
               all_ready_at=None if None in looked.values() else max(looked.values()),
               admission_steps=len(steps), first_admission=min(steps, default=None), last_admission=max(steps, default=None))
    return out


def shown(n, seed, arm, r, items, end):
    """What the run would have shown at this length."""
    blocks = [b for b in r["blocks"] if b[0] + block <= end]
    coarse = [b for b in blocks if b[0] % 1000 == 0 and (b[0]//1000).bit_count() == 1]
    last = coarse[-1]
    return dict(drawers=n, seed=seed, arm=arm, pulls=end, T=arrives(coarse, pin[n]), fine=arrives(blocks, pin[n]), check=last[0],
                D=last[1], below=int(last[1] < pin[n]), **by_kind(n, last), **(grown(n, items, end) if arm in item_arms else {}))


def seed_row(n, seed, arm, r, items):
    """A run at its full length, with what it cost."""
    out = dict(drawers=n, seed=seed, arm=arm, T=r["T"], fine=r["fine"], D=r["final"][1], below=int(r["final"][1] < pin[n]),
               second_half=r["selection"], **by_kind(n, r["final"]))
    if arm in item_arms:
        out.update(grown(n, items, r["head_updates"]), pulls_missed=sum(v["missed"] or 0 for v in items),
                   pulls_added=sum(v["extra"] or 0 for v in items))
        g = r["growth"]
        if arm != "supplied":
            out.update(asked=g["asked"], refused=g["refused"], refused_hosts=sum(map(bool, g["refusals_by_host"])), full_at=g["first_full"])
    out.update((k, r[k]) for k in ("head_weights", "head_reserved", "head_auxiliary", "source_weights", "source_reserved", "source_auxiliary",
                                   "test_initial", "test_weights", "head_updates", "source_updates", "test_fits",
                                   "processor_seconds", "steps_per_second", "peak_heap_bytes"))
    return out


def study(job):
    """The rows of one stream."""
    n, seed = job
    results, stream = runs(n, seed)
    where = replay.places(n, stream)
    ends = lengths(n)
    windows = [(end - 512*n + 1, end + 1) for end in ends]
    known, out = {}, dict(lengths=[], seeds=[], items=[], causes=[], gaps=[])
    for arm, r in results.items():
        rows = found.item_rows(n, seed, arm, r) if arm in item_arms else []
        out["lengths"] += [shown(n, seed, arm, r, rows, end) for end in ends]
        if n == look.n:
            out["seeds"].append(seed_row(n, seed, arm, r, rows))
        if arm not in item_arms:
            continue
        blocks = [*(b for b in r["blocks"] if (b[0]//1000).bit_count() == 1 and b[0] % 1000 == 0), r["final"]]
        saved = {(b[0], host): d for b in blocks for host, _, _, d in b[7]}
        records = {v["host"]: v for v in r["items"]}
        tables, offs = {}, []
        for row in rows:
            v = records[row["host"]]
            row.update(waited=sum(replay.between(where[2*v["host"] + bit], 1, v["born"] + 1) for bit in (0, 1)))
            if v["looked"] is None:
                continue
            at = [b[0] for b in blocks if b[0] >= v["looked"]]
            # The two found arms share their items up to the smaller limit.
            key = v["host"], v["born"]
            if key not in known or arm == "supplied":
                known[key] = replay.item(n, stream, where, v, windows, at), replay.watched(n, stream, where, v)
            again, fewest = known[key]
            offs.append(replay.agree(n, v, again, at, saved))
            tables[row["host"]] = again
            row.update(watched_fewest=fewest, own_fewest=min(again["own"], default=None),
                       own_fewest_usual=min(again["had"][0], default=None) if v["looked"] <= ends[0] else None,
                       window_error=sum(b[1] for b in again["windows"][-1])/(512*n) if v["looked"] < windows[-1][0] else None)
        replay.mostly(offs)
        out["items"] += rows
        if n == look.n:
            out["causes"] += found.cause_rows(n, seed, arm, r, rows)
        if arm != "found-half":
            out["gaps"] += gap_rows(n, seed, arm, rows, tables, windows)
    return out


def gap_rows(n, seed, arm, rows, tables, windows):
    """Item error by the time since the last pull of its cause, over the last 512N pulls of each
    length, for the items that had looked before them."""
    for i, (low, high) in enumerate(windows):
        for kind in kinds[:2]:
            own = [tables[v["host"]]["windows"][i] for v in rows if v["kind"] == kind and v["looked"] is not None and v["looked"] < low]
            for j, name in enumerate(replay.bins):
                steps, error, answer, truth = (sum(t[j][k] for t in own) for k in range(4))
                if steps:
                    yield dict(drawers=n, seed=seed, arm=arm, pulls=high - 1, kind=kind, since=name, items=len(own), steps=steps,
                               error=error/steps, answer=answer/steps, belief=truth/steps)


def exponents(n):
    """How fast a head's step lets the squared error fall, as a power of 1 + k/1000 after k labels.

    The step is 0.1/(1 + k/1000) over the squared length of the input. So a weight that reads one
    belief should close its gap by the factor (1 + k/1000)^(-100 v/s), with v the variance of that
    belief and s the mean squared length, and the squared error by twice that power. This takes the
    beliefs as independent and exact and leaves out noise. A cause is pulled with a chance p at
    each step, and a memory that decays by r a step then averages p r/(1 - (1 - p) r).
    """
    def kept(r, p):
        return p*r/(1 - (1 - p)*r)
    once, twice = kept(1 - 1/n, 1/n), kept((1 - 1/n)**2, 1/n)
    sticking, bit = twice - once**2, kept((1 - .32/n)**2, 4/n)/4
    size = 1 + n/8*(1/4 + bit) + n/4*(sticking + (1 - once)**2)
    return dict(convention=200*bit/size, sticking=200*sticking/size)


def decay(rows):
    """The same power between neighbouring checks of the doubling grid, on the mean of the seeds."""
    out, power = [], exponents(look.n)
    for arm in look.settings["phases"]["first"]:
        own = [r["blocks"] for r in rows[arm]]
        checks = [4096000*2**k for k in range(5)]
        for kind in kinds[:2]:
            errors = [mean(by_kind(look.n, b)[kind] for blocks in own for b in blocks if b[0] == at) for at in checks]
            for i in range(4):
                a, b = (1 + at/(2*look.n)/1000 for at in checks[i:i+2])
                out.append({"arm": arm, "kind": kind, "from": checks[i], "to": checks[i+1], "error_from": errors[i], "error_to": errors[i+1],
                            "power": log(errors[i]/errors[i+1])/log(b/a), "from_step_alone": power[kind]})
    return out


def write(name, rows):
    with fresh.e2["output"](look.root / f"{name}.csv") as f:
        writer = csv.DictWriter(f, dict.fromkeys(k for r in rows for k in r), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(name, len(rows), flush=True)


def main():
    fresh.check_commands()
    look.check_commands()
    with ProcessPoolExecutor(max_workers=3) as pool:
        done = list(pool.map(study, jobs()))
    order = {arm: i for i, arm in enumerate(look.arms)}
    for name in ("lengths", "seeds", "items", "causes", "gaps"):
        rows = sorted((row for own in done for row in own[name]), key=lambda r: (r["drawers"], order[r["arm"]], r["seed"]))
        write(name, rows)
    write("decay", decay({arm: [fresh.load(look.folder(seed) / f"{arm}.json")["result"] for seed in look.seeds()]
                          for arm in look.settings["phases"]["first"]}))


if __name__ == "__main__":
    main()
