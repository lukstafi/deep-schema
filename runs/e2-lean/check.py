"""Check the records, tables and verdict in runs/e2-lean without study.py, tables.py or rule.py.

The work on each stream is that of runs/e2-change/check.py, whose head says what it holds: the
stream is made again, the exact filter is worked out from the recorded places alone, every arrival,
mean and count is computed again from the blocks and items, and the life of every item is replayed
from the pulls. The commands are written out here, whatever settings.json says.

Centred heads add three things to a record. Each input has a running mean, so the heads keep two
more numbers for each. The means are listed, one for each item. And each item that went by its own
look has a row in folds. All three are held against the items here.

Then come the tables, and the verdict from the words of the rule. The receipts of the replay are
held against the records of runs/e2-pair. The files that decide must have been the same at every
record's commit as they are now.

Boundary: no learner runs, so a learner's own errors, the means and the machine's figures are what
the runs printed. Reads fixed records and writes nothing. Runs only the generator built in this
checkout, for up to four streams at once. No arguments.
"""
from concurrent.futures import ProcessPoolExecutor
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess

spec = importlib.util.spec_from_file_location("change_check", "runs/e2-change/check.py")
change = importlib.util.module_from_spec(spec)
spec.loader.exec_module(change)
fresh, root, n, seeds = change.fresh, Path("runs/e2-lean"), 64, range(20271, 20301)
starts = {"lean-kept": ("kept", ""), "lean-weeded": ("kept", "stale=remove"), "lean-fresh": ("fresh", "")}
rivals = {("lean-kept", "lean-fresh"), ("lean-kept", "lean-weeded"), ("lean-weeded", "lean-fresh")}
decisive = (*(root / name for name in ("settings.json", "rule.py", "study.py")), Path("runs/e2-change/tables.py"), Path("runs/e2-change/settings.json"))
tables = (("seeds", ("drawers", "arm", "seed")), ("table", ("drawers", "arm")), ("pairs", ("drawers", "grid", "arm", "against")))
usual_read, usual_beside = change.read, change.beside_kept


def expected(drawers, settings, phase):
    """What each arm's command must say after the drawers, the group, the seed and the pulls."""
    if {arm: (own["start"], own.get("words", "")) for arm, own in settings["arms"].items()} != starts or drawers != n:
        raise ValueError("MISMATCH arms")
    found = json.loads(Path("runs/e2-fresh/settings.json").read_text())["commands"][str(n)]["found-wide"]
    words = [w for w in found.split() if w != "after=10"]
    return {arm: [*words, "copies=first", "step=centred", *more.split(), f"change={65536*n}:{start}"] for arm, (start, more) in starts.items()}


def uncentred(r):
    """The record as heads without means would leave it, after holding what centring adds."""
    if r is None:
        return None
    r = dict(r, before=uncentred(r.get("before")))
    if r["failed"] is not None:
        return r
    if len(r["means"]) != len(r["items"]) or not all(0 <= m <= 1 for m in r["means"]):
        raise ValueError("MISMATCH means")
    if [f[:2] for f in r.get("folds", [])] != [[at, host] for at, host, _, by in r["removals"] if by is None]:
        raise ValueError("MISMATCH folds")
    return dict({k: v for k, v in r.items() if k not in ("means", "folds")}, head_auxiliary=r["head_auxiliary"] - 2*len(r["items"]))


def read(n, own, r, *more):
    return usual_read(n, own, uncentred(r), *more)


def beside_kept(runs, split):
    usual_beside({arm: uncentred(r) for arm, r in runs.items()}, split)


# change.one looks these up by name, in each process that imports this file.
change.root = fresh.root = root
change.expected, change.read, change.beside_kept = expected, read, beside_kept


def one(job):
    """The work on one stream, with the commit that its own record names beside those of the runs."""
    n, seed, rows, programs, commits, *more = change.one(job)
    made = json.loads((change.root / job[0] / f"{n}-{seed}" / "stream.json").read_text())["commit"]
    return n, seed, rows, programs, commits | {made}, *more


def judge(earlier, later):
    """The rule for Q3 and the two answers, from each arm's thirty times before the change and
    after it, None for a miss."""
    if any(len(v) != 30 for v in (*earlier.values(), *later.values())) or later.keys() != starts.keys():
        raise ValueError("MISMATCH number of seeds")
    came = {arm: sum(t is not None for t in v) for arm, v in later.items()}
    recovers = {arm: "yes" if k >= 16 else "no" if k <= 14 else "no verdict" for arm, k in came.items()}
    judged = sum(t is not None for t in earlier["lean-kept"]) >= 16

    def beside(a, b):
        own = change.lead(later[a], later[b])
        ahead = own["earlier"] - own["later"]
        if abs(ahead) >= 12:
            return "faster" if ahead > 0 else "slower"
        return "no clear difference" if min(came[a], came[b]) >= 16 else "no verdict"

    versus = {a: {y: beside(x, y) for x, y in rivals if x == a} for a in ("lean-kept", "lean-weeded")}

    def well(arm):
        start = versus[arm]["lean-fresh"]
        if came[arm] <= 14 or start == "slower":
            return "no"
        return "yes" if came[arm] >= 16 and start != "no verdict" else "undecided"
    if not judged:
        return dict(judged=False, arms={"lean-fresh": dict(recovers=recovers["lean-fresh"])}, first="undecided", second="undecided", exit_test="not met")
    kept, first = well("lean-kept"), well("lean-weeded")
    if kept == "yes":
        second = "no"
    elif first == "no":
        second = "does not arise"
    elif first == "yes" and kept == "no":
        second = "yes" if versus["lean-kept"]["lean-weeded"] == "slower" else "not shown"
    else:
        second = "undecided"
    return dict(judged=judged, arms={"lean-kept": dict(recovers=recovers["lean-kept"], against=versus["lean-kept"], as_well=kept),
                                     "lean-weeded": dict(recovers=recovers["lean-weeded"], against=versus["lean-weeded"], as_well=first),
                                     "lean-fresh": dict(recovers=recovers["lean-fresh"])},
                first=first, second=second, exit_test="not met" if {first, second} & {"undecided", "not shown"} else "met")


def compare(settings, runs, written, order):
    """The three tables against the rows worked out here. Runs holds each arm's rows in this
    order of the seeds, and the tables must name these seeds and no others."""
    by_seed, by_arm, pairs = written
    if by_seed.keys() != {(str(n), arm, str(seed)) for arm in starts for seed in order} or by_arm.keys() != {(str(n), arm) for arm in starts}:
        raise ValueError("MISMATCH rows")
    if pairs.keys() != {(str(n), grid, a, b) for grid in ("T", "fine") for a, b in rivals}:
        raise ValueError("MISMATCH pairs")
    for arm, rows in runs.items():
        for seed, row in zip(order, rows, strict=True):
            fresh.compare(by_seed[str(n), arm, str(seed)], row, f"{arm} on {seed}")
        fresh.compare(by_arm[str(n), arm], change.total_row(arm, settings["arms"][arm], rows), arm)
    for (_, grid, a, b), row in pairs.items():
        fresh.compare(row, change.pair(*([r[grid] for r in runs[arm]] for arm in (a, b))), f"{a} against {b}")


def replays(program):
    """Each receipt names the record of runs/e2-pair that the program repeated, with the digest of
    all that it says but for the machine and its times."""
    skip = {"processor_seconds", "steps_per_second", "peak_heap_bytes", "ocaml", "host_id"}
    digest = lambda value: hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()

    def plain(r):
        # The record at the change goes in as its own digest.
        return digest({k: plain(v) if k == "before" and v is not None else v for k, v in r.items() if k not in skip})
    for arm in starts:
        there = Path(f"runs/e2-pair/64-20031/{arm}-centred.json")
        own, old = (json.loads(p.read_text()) for p in (root / "replay/64-20031" / f"{arm}.json", there))
        if (own["command"], own["sha256"], own["program"], own["result"]["repeats"], own["result"]["plain"]) != (
                old["command"], old["sha256"], program, str(there), plain(old["result"])):
            raise ValueError(f"MISMATCH replay of {arm}")


def frozen(commits):
    """Refuse a run made under other files than these. Two of them belong to runs/e2-change, so say
    whose records an edit there costs."""
    for commit in commits:
        for path in decisive:
            if subprocess.run(["git", "show", f"{commit}:{path}"], capture_output=True).stdout != path.read_bytes():
                raise ValueError(f"MISMATCH {path} at {commit}. The records of {root} are frozen to that version, so any edit of the file voids them")


def main():
    settings, pin = json.loads((root / "settings.json").read_text()), fresh.pins(Path("reference/expected.txt").read_text())[n]
    runs, programs, commits = {arm: [] for arm in starts}, set(), set()
    with ProcessPoolExecutor(max_workers=4) as pool:
        for _, seed, rows, made_by, at, items, crossed, lived, odd, worst in pool.map(one, [("series", n, seed, settings, pin) for seed in seeds]):
            programs |= made_by
            commits |= at
            for arm in starts:
                runs[arm].append(rows[arm])
            print(f"{seed}: stream, filter and {len(rows)} runs agree, {items} items rebuilt, {crossed} looks across the change, {lived} items came and "
                  f"went as they should, {odd[0]} went from an unchanged cause and {odd[1]} of them had chosen a wrong pull, "
                  f"outcomes within {worst:.1f} standard deviations", flush=True)
    if len(programs) != 1:
        raise ValueError("MISMATCH programs")
    replays(*programs)
    frozen(commits)
    compare(settings, runs, [fresh.rows(f"{name}.csv", *keys) for name, keys in tables], seeds)
    saved, again = json.loads((root / "verdict.json").read_text()), judge(
        {arm: [r["before_fine"] for r in runs[arm]] for arm in ("lean-kept", "lean-weeded")}, {arm: [r["fine"] for r in runs[arm]] for arm in starts})
    again.update(says=f"{settings['says']['first'][again['first']]} {settings['says']['second'][again['second']]}",
                 failed=[f"{arm} on {seed}" for arm in starts for seed, r in zip(seeds, runs[arm]) if r["failed_at"] is not None])
    if saved != again:
        raise ValueError("MISMATCH verdict")
    print("tables, replays and verdict agree", programs, sorted(commits), again["says"], flush=True)


if __name__ == "__main__":
    main()
