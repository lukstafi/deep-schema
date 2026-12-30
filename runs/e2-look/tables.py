"""Write the tables of the look at 256 drawers from its records. No learner runs.

Read the fixed records of runs/e2-look and, for 16 and 64 drawers, those of the same seeds in
runs/e2-fresh/trial. Make each stream again and refuse one whose digest differs. Write fixed
paths in runs/e2-look only, under the rules at the head of look.py. Nothing is written unless
every run that belongs to a table is there, whole, with the command that its settings give it.

lengths.csv says what each run would have shown had it stopped earlier. A run never looks at its
own length while it learns, so a longer one starts with the shorter one. gaps.csv and the
examples in items.csv come from replay.py, which learns every item again and refuses any that
differs from the learner's record. heads.csv sets the heads' error beside what their step alone
leaves. At 256 drawers the found arms are here only if the handed items arrive,
as settings.json says.
"""
from concurrent.futures import ProcessPoolExecutor
import csv
import hashlib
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


def one(programs):
    if len(programs) != 1:
        raise ValueError("MISMATCH programs")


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
    one(programs)
    out.pop("stream")
    if any(r["failed"] is not None for r in out.values()):
        raise ValueError(f"MISMATCH a run of {folder} failed")
    return out, replay.pulls(n, data), programs.pop()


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


def scored(r, item):
    """The learner's own error of an item in every block that begins after its look, on the finer
    grid too, and in the final one."""
    return {b[0]: d for b in (*r["blocks"], r["final"]) if b[0] >= item["looked"] for host, _, _, d in b[7] if host == item["host"]}


def study(job):
    """The rows of one stream."""
    n, seed = job
    results, stream, program = runs(n, seed)
    where = replay.places(n, stream)
    ends = lengths(n)
    windows = [(end - 512*n + 1, end + 1) for end in ends]
    known, out = {}, dict(program=(n == look.n, program), lengths=[], seeds=[], items=[], causes=[], gaps=[])
    for arm, r in results.items():
        rows = found.item_rows(n, seed, arm, r) if arm in item_arms else []
        out["lengths"] += [shown(n, seed, arm, r, rows, end) for end in ends]
        if n == look.n:
            out["seeds"].append(seed_row(n, seed, arm, r, rows))
        if arm not in item_arms:
            continue
        records = {v["host"]: v for v in r["items"]}
        tables, offs = {}, []
        for row in rows:
            v = records[row["host"]]
            row.update(waited=sum(replay.between(where[2*v["host"] + bit], 1, v["born"] + 1) for bit in (0, 1)))
            if v["looked"] is None:
                continue
            # The two found arms share their items up to the smaller limit.
            key = v["host"], v["born"]
            if key not in known or arm == "supplied":
                known[key] = replay.item(n, stream, where, v, windows, [*scored(r, v)]), replay.watched(n, stream, where, v)
            again, fewest = known[key]
            offs.append(replay.agree(n, v, again, scored(r, v)))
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


def expected(n, kind, labels):
    """The heads' mean squared error on one kind of cause after so many labels, had they nothing
    but exact beliefs and their step to go by.

    It follows the mean of a head's update. The head starts at one half and should come to read
    one belief alone. What its weights still lack is e, and each label takes e to
    e - step/size * (V + m m') e. Here m is the mean input, the bias included, V the variances of
    the beliefs on the diagonal, size the mean squared length of the input and step
    0.1/(1 + k/1000) at the k-th label. The error is e' (V + m m') e. This takes the beliefs as
    independent, puts the mean of the length in place of the length and leaves out noise. Nothing
    is fitted. Weights of the same kind stay equal, so four numbers stand for e.
    """
    def kept(r, p):
        """The mean of r^k over the steps since a pull that has the chance p at each step."""
        return p*r/(1 - (1 - p)*r)
    closed, bit = kept(1 - 1/n, 1/n), kept((1 - .32/n)**2, 4/n)/4
    refill = kept((1 - 1/n)**2, 1/n) - closed**2
    # The bias, the weight on the head's own cause, and any on another convention or sticking drawer.
    own = kind == "convention"
    variance, level = (0, bit if own else refill, bit, refill), (1, .5 if own else 1 - closed, .5, 1 - closed)
    count = 1, 1, n//8 - own, n//4 - (not own)
    size = 1 + n/8*(bit + .25) + n/4*(refill + (1 - closed)**2)
    lack, out = [-.5, 1., 0., 0.], []
    for k in range(max(labels) + 1):
        shift = sum(c*m*e for c, m, e in zip(count, level, lack))
        if k in labels:
            out.append(shift**2 + sum(c*v*e*e for c, v, e in zip(count, variance, lack)))
        step = .1/(1 + (k + 1)/1000)/size
        lack = [e - step*(v*e + m*shift) for e, v, m in zip(lack, variance, level)]
    return out


def head_rows(n, runs):
    """The last five checks of the doubling grid, as means over the seeds."""
    checks = [1000*2**(k + {16: 6, 64: 8, 256: 12}[n]) for k in range(5)]
    for kind in kinds[:2]:
        own = expected(n, kind, [at//(2*n) for at in checks])
        for at, value in zip(checks, own, strict=True):
            exact, handed = (mean(by_kind(n, b)[kind] for r in runs[arm] for b in r["blocks"] if b[0] == at) for arm in ("oracle", "supplied"))
            yield dict(drawers=n, kind=kind, check=at, labels=at//(2*n), step_alone=value, exact_beliefs=exact, handed_items=handed)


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
    one({program for here, program in (own["program"] for own in done) if here})
    order = {arm: i for i, arm in enumerate(look.arms)}
    for name in ("lengths", "seeds", "items", "causes", "gaps"):
        rows = sorted((row for own in done for row in own[name]), key=lambda r: (r["drawers"], order[r["arm"]], r["seed"]))
        write(name, rows)
    records = {(n, seed): fresh.folder("trial", n, seed) if n != look.n else look.folder(seed) for n, seed in jobs()}
    write("heads", [row for n in sizes for row in head_rows(n, {
        arm: [fresh.load(records[n, seed] / f"{arm}.json")["result"] for seed in look.seeds()] for arm in ("oracle", "supplied")})])


if __name__ == "__main__":
    main()
