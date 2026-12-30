"""Check the records, tables and verdict in runs/e2-256 without study.py, tables.py or rule.py.

Make each stream again and compare its digests. Find every arrival from the saved errors, on grids
that are worked out here, and hold the checks of the denser grid against the blocks that the runs
saved before it. Count items, copies, causes and times from the events, and rebuild every item's look
from the stream. Compute each figure of the four tables, then the verdicts from the rule's words.

What the heads answered has no second learner here. The replays say that the learner is that of
runs/e2-centre: their receipts are held against its records.

Reads fixed records and writes nothing. Runs only the generator built in this checkout.
"""
from concurrent.futures import ProcessPoolExecutor
import csv
import hashlib
import json
from math import isclose, log2
from pathlib import Path
import runpy
from statistics import mean, median
import subprocess

root, n, block, length, seeds = Path("runs/e2-256"), 256, 10000, 262144*256, range(20301, 20311)
centre, fresh = runpy.run_path("runs/e2-centre/check.py"), runpy.run_path("runs/e2-fresh/check.py")
look = runpy.run_path("runs/e2-look/check.py")
cause, arrives, spread, compare = (fresh[k] for k in ("cause", "arrives", "spread", "compare"))
counted, group, generator, pin = centre["counted"], centre["group"], fresh["generator"], look["pins"]()[n]
found = {"first-half": "finding with at most N/2 items", "found-wide": "finding with at most 2N items"}
sources, handed, grids = (*found, "supplied", "oracle"), "supplied", ("T", "fine", "finest")
frozen = ("settings.json", "rule.py", "study.py")
volatile = ("ocaml", "host_id", "processor_seconds", "steps_per_second", "peak_heap_bytes")


def words(m, source):
    return [*centre["words"](m, source, "centred"), "grid=16"]


def starts(per, steps):
    """The checks of a grid. The root is taken of whole numbers, so nothing here rounds twice."""
    out, j = [], 0
    while True:
        # The whole number nearest 1000 x 2^(j/per), from its power.
        goal, at = 1000**per*2**j, round(1000*2**(j/per))
        if not (2*at - 1)**per <= goal*2**per <= (2*at + 1)**per:
            raise ValueError("MISMATCH a check")
        if at + block > steps:
            return out
        out.append(at)
        j += 1


def reached(r, steps):
    """The three arrivals of a run, after checking that every check is there and that the runs'
    own blocks agree with the denser grid."""
    dense, usual = starts(16, steps), starts(4, steps)
    if [c[0] for c in r["checks"]] != dense or [b[0] for b in r["blocks"]] != usual:
        raise ValueError("MISMATCH checks")
    by = {c[0]: c for c in r["checks"]}
    for b in r["blocks"]:
        own = group(n, b[6])
        if by[b[0]][1] != b[1] or not all(isclose(x, own[k], rel_tol=1e-9) for x, k in zip(by[b[0]][2:], ("convention", "sticking", "coin"), strict=True)):
            raise ValueError(f"MISMATCH error at {b[0]}")
    return dict(T=arrives([b for b in r["blocks"] if b[0] in starts(1, steps)], pin), fine=arrives(r["blocks"], pin), finest=arrives(r["checks"], pin))


def judge(own, other):
    """The rule from its words: found items against handed ones, None for a miss."""
    if len(own) != 10 or len(other) != 10:
        raise ValueError("MISMATCH number of streams")
    a, b = (sorted(t for t in times if t is not None) for times in (own, other))
    # Twice each median, so that the middle two need no division.
    double = [times[len(times)//2] + times[(len(times) - 1)//2] if times else None for times in (a, b)]
    over = None if None in double else double[0] - 2*double[1]
    if len(b) < 6:
        verdict = "undecided"
    elif len(a) < 5:
        verdict = "fails"
    elif len(a) == 5:
        verdict = "no verdict"
    else:
        verdict = "fails" if over > 4 else "holds"
    middles = [None if d is None else d/2 for d in double]
    return dict(verdict=verdict, tie=over is not None and -4 <= over <= 4, arrivals=len(a), median=middles[0], handed_arrivals=len(b),
                handed_median=middles[1], ratio=None if over is None else middles[0]/middles[1])


def verdicts(times, failed):
    out = {name: dict(grid=grid, **{says: judge(times[source, grid], times[handed, grid]) for source, says in found.items()})
           for name, grid in (("decides", "finest"), ("beside", "T"))}
    agree = {says: out["decides"][says]["verdict"] == out["beside"][says]["verdict"] for says in found.values()}
    return dict(out, grids_agree=agree, failed=failed)


def items(r):
    """What seeds.csv says of the items at the end of a run."""
    alive, errors = r["items"], {(v[0], v[1]): v[3] for v in r["final"][7]}
    of, born = [cause(n, v["host"]) for v in alive], sorted({e[0] for e in r["growth"]["events"]})
    gaps = [b - a for a, b in zip(born, born[1:])]
    ready = [v for v in alive if v["looked"] is not None]
    out = dict(items=len(alive), copies=sum(c is not None for c in of) - len(set(of) - {None}), gap=median(gaps) if gaps else None,
               pulls_missed=sum(len({*v["true"]} - {*v["selected"]}) for v in ready), pulls_added=sum(len({*v["selected"]} - {*v["true"]}) for v in ready),
               refused=sum(r["growth"]["refusals_by_host"]), silenced=sum(r.get("silenced_by_host", [])),
               source_weights=2*sum(1 + 2*len(v["selected"]) for v in ready))
    for kind, own in (("convention", lambda c: c is not None and c < n//8), ("sticking", lambda c: c is not None and c >= n//8)):
        there = [errors[v["host"], v["born"]] for c, v in zip(of, alive) if own(c)]
        out[f"{kind}_item"] = mean(there) if there else None
    return out


def figures(source, r):
    """The row of seeds.csv for a run."""
    out = dict(failed_at=r["failed"], T=None, fine=None, finest=None)
    if r["failed"] is not None:
        if any(r[k] is not None for k in grids):
            raise ValueError("MISMATCH arrival of a failed run")
        return out
    out.update(reached(r, length))
    if any(out[k] != r[k] for k in grids):
        raise ValueError("MISMATCH arrival")
    if r["final"][0] != length - block:
        raise ValueError("MISMATCH length")
    out.update(D=r["final"][1], second_half=r["selection"], **group(n, r["final"][6]), **{k: r[k] for k in volatile[2:]})
    inputs, tested = 96, 0
    if source != "oracle":
        out.update(counted(n, r, length))
        out.update(items(r))
        out["waited"] = None if None in (out["finest"], out["all_ready_at"]) else out["finest"] - out["all_ready_at"]
        inputs, tested = out["items"], 0 if source == handed else 2*n*(7*2*n + 3)
        if out["made"] != inputs + out["removed"]:
            raise ValueError("MISMATCH items made and removed")
        if inputs > {"found-wide": 2*n}.get(source, n//2):
            raise ValueError("MISMATCH limit")
    out.update(head_weights=(inputs + 1)*2*n, test_initial=tested, source_weights=out.get("source_weights", 0))
    if any(r[k] != out[k] for k in ("head_weights", "test_initial", "source_weights")):
        raise ValueError("MISMATCH weights")
    return out


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def record(path, command, sha=None):
    """A whole record under the command it must have."""
    own = json.loads(path.read_text())
    if own["command"] != command or sha not in (None, own["sha256"]):
        raise ValueError(f"MISMATCH command or stream of {path}")
    if own["checksum"] != digest({k: v for k, v in own["result"].items() if k not in volatile[2:]}):
        raise ValueError(f"MISMATCH checksum of {path}")
    return own


def one(seed):
    """Everything about one stream."""
    folder, make = root/"series"/str(seed), [generator, "--generate", str(n), "4", str(seed), str(length)]
    if {p.name for p in folder.iterdir()} != {f"{k}.json" for k in ("stream", *sources)}:
        raise ValueError(f"MISMATCH runs of {seed}")
    records = {"stream": record(folder/"stream.json", make)}
    # This makes the stream and compares it with the digest that every record names.
    sha, (data, md5) = records["stream"]["sha256"], look["stream"](n, seed, records["stream"])
    if (records["stream"]["result"]["sha256"], records["stream"]["result"]["md5"]) != (sha, md5):
        raise ValueError(f"MISMATCH digests of {seed}")
    rows, looks = {}, {}
    for source in sources:
        own = records[source] = record(folder/f"{source}.json", [generator, str(n), "4", str(seed), str(length), *words(n, source)], sha)
        r = own["result"]
        if r["stream_digest"] != md5 or r["failed"] is None and r["head_updates"] != length:
            raise ValueError(f"MISMATCH run of {source} on {seed}")
        rows[source] = figures(source, r)
        for v in r.get("items", []) if r["failed"] is None else []:
            key = v["host"], v["born"]
            if key not in looks:
                looks[key] = look["rebuild"](data, dict(v, drawers=n), "evidence:0.001:A/8", 1024)
            if {k: v.get(k) for k in looks[key]} != looks[key]:
                raise ValueError(f"MISMATCH look of {key} in {source} on {seed}")
    # What deadline.csv needs, with the allowed time still to come.
    late = {source: dict(checks=records[source]["result"]["checks"], growth=records[source]["result"]["growth"], items=records[source]["result"].get("items"),
                         removals=records[source]["result"].get("removals", [])) for source in found if rows[source]["failed_at"] is None}
    return seed, rows, late, {r["program"] for r in records.values()}, {r["commit"] for r in records.values()}, len(looks)


def table(name, *keys):
    with open(root/f"{name}.csv", newline="") as f:
        rows = list(csv.DictReader(f))
    out = {tuple(r.pop(k) for k in keys): r for r in rows}
    if len(out) != len(rows):
        raise ValueError(f"MISMATCH {name} has a row twice")
    return out


def matched(name, keys, expected):
    """A table has these rows and no others, and every figure agrees."""
    rows = table(name, *keys)
    if set(rows) != set(expected):
        raise ValueError(f"MISMATCH rows of {name}")
    for key, own in expected.items():
        compare(rows[key], own, f"{name} {key}")


def summed(by):
    """The rows of table.csv: every figure of a source over its streams."""
    out = {}
    for source in sources:
        own = [by[seed, source] for seed in seeds]
        for k in {k: 0 for r in own for k in r if k != "failed_at"}:
            there = [r[k] for r in own if r.get(k) is not None]
            low, middle, high = spread(there)
            whole = there and all(r["failed_at"] is None for r in own)
            out[source, k] = dict(streams=len(there), mean=mean(there) if whole else None, least=min(there, default=None), low=low, median=middle, high=high,
                                  most=max(there, default=None))
    return out


def beside(times):
    out = {}
    for source in found:
        for grid in grids:
            a, b = times[source, grid], times[handed, grid]
            own, pairs = judge(a, b), [(x, y) for x, y in zip(a, b) if x is not None and y is not None]
            low, middle, high = spread([x/y for x, y in pairs])
            out[source, grid] = dict(arrivals=own["arrivals"], handed_arrivals=own["handed_arrivals"], median=own["median"], handed_median=own["handed_median"],
                                     ratio_of_medians=own["ratio"], steps=None if own["ratio"] is None else 16*log2(own["ratio"]/2), joint=len(pairs),
                                     low=low, paired=middle, high=high, within_twice=sum(x - 2*y <= 2 for x, y in pairs))
    return out


def allowed(times, late):
    """The rows of deadline.csv."""
    middle, out = judge(times["first-half", "finest"], times[handed, "finest"])["handed_median"], {}
    for (seed, source), r in late.items() if middle is not None else []:
        at, d, *errors = [c for c in r["checks"] if c[0] <= 2*middle + 2][-1]
        own = counted(n, r, at)
        out[str(seed), source] = dict(allowed=2*middle + 2, check=at, D=d, convention=errors[0], sticking=errors[1], coin=errors[2], below=int(d < pin),
                                      no_item=own["missed"], not_ready=own["not_ready"])
    return out


def begun(seed):
    """The digest of a prefix, cut from the stream of a record in runs/e2-centre."""
    raw = subprocess.check_output([generator, "--generate", str(n), "4", str(seed), str(length)])
    saved = json.loads(Path(f"runs/e2-centre/256-{seed}/stream.json").read_text())
    if hashlib.sha256(raw).hexdigest() != saved["sha256"]:
        raise ValueError(f"MISMATCH stream of {seed}")
    return hashlib.md5(raw[:2*(4194304 + 1)]).hexdigest()


def replays(program, prefixes):
    """Each receipt names a record of runs/e2-centre, its digest without the machine's figures, its
    stream and the same arrivals. A prefix ends too early for the latter."""
    whole = [(256, 20031, length), *((m, seed, 65536*m) for m in (16, 64) for seed in (20031, 20032, 20033))]
    want = {(m, seed, source, steps) for m, seed, steps in [*whole, (256, 20032, 4194304), (256, 20033, 4194304)] for source in sources}
    if {p.relative_to(root/"replay").as_posix() for p in (root/"replay").glob("*/*")} != {f"{m}-{seed}/{source}.json" for m, seed, source, _ in want}:
        raise ValueError("MISMATCH replays")
    for m, seed, source, steps in want:
        path, there = root/"replay"/f"{m}-{seed}"/f"{source}.json", Path(f"runs/e2-centre/{m}-{seed}/{source}-centred.json")
        own, old = record(path, [generator, str(m), "4", str(seed), str(steps), *words(m, source)]), json.loads(there.read_text())["result"]
        r = own["result"]
        plain = {k: v for k, v in old.items() if k not in volatile}
        if (r["repeats"], r["pulls"], r["plain"], own["program"]) != (
                str(there), steps, digest(plain), program):
            raise ValueError(f"MISMATCH receipt {path}")
        if r["md5"] != (old["stream_digest"] if (m, seed, steps) in whole else prefixes[seed]):
            raise ValueError(f"MISMATCH stream of {path}")
        by = {c[0]: c[1] for c in r["checks"]}
        if [*by] != starts(16, steps) or any(by[b[0]] != b[1] for b in old["blocks"] if b[0] + block <= steps):
            raise ValueError(f"MISMATCH checks of {path}")
        if (m, seed, steps) in whole and (r["T"], r["fine"]) != (old["T"], old["fine"]):
            raise ValueError(f"MISMATCH arrival of {path}")
    return len(want)


def then(commit, name):
    return subprocess.run(["git", "show", f"{commit}:{root/name}"], capture_output=True).stdout


def main():
    if {p.name for p in (root/"series").iterdir()} != set(map(str, seeds)):
        raise ValueError("MISMATCH streams")
    by, late, programs, commits = {}, {}, set(), set()
    with ProcessPoolExecutor(max_workers=3) as pool:
        early = {seed: pool.submit(begun, seed) for seed in (20032, 20033)}
        for seed, rows, own, made_by, at, looks in pool.map(one, seeds):
            by.update({(seed, source): r for source, r in rows.items()})
            late.update({(seed, source): r for source, r in own.items()})
            programs |= made_by
            commits |= at
            print(seed, "stream, four runs and", looks, "looks agree", flush=True)
    prefixes = {seed: f.result() for seed, f in early.items()}
    if len(programs) != 1:
        raise ValueError("MISMATCH programs")
    for commit in commits:
        if any(then(commit, name) != (root/name).read_bytes() for name in frozen):
            raise ValueError(f"MISMATCH the rule, the commands or the runner at {commit}")
    times = {(source, grid): [by[seed, source][grid] for seed in seeds] for source in sources for grid in grids}
    matched("seeds", ("seed", "source"), {(str(seed), source): r for (seed, source), r in by.items()})
    matched("table", ("source", "figure"), summed(by))
    matched("ratios", ("source", "grid"), beside(times))
    matched("deadline", ("seed", "source"), allowed(times, late))
    saved, again = json.loads((root/"verdict.json").read_text()), verdicts(times, [f"{s} on {seed}" for (seed, s), r in by.items() if r["failed_at"] is not None])
    changed = saved.pop("changed_since")
    if sorted(saved.pop("failed")) != sorted(again.pop("failed")) or saved != again:
        raise ValueError("MISMATCH verdict")
    print(f"{replays(*programs, prefixes)} replays, {len(by)} runs, the tables and the verdict agree, commits {sorted(commits)}, changed since: {changed}", flush=True)


if __name__ == "__main__":
    main()
