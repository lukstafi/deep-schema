"""Check the records and tables in runs/e2-copies without study.py or tables.py. The figures
that runs/e2-fresh has too are computed again by runs/e2-fresh/check.py, every column of them.
Here every item's life is replayed from the events and the removals, and each removal is held
against the rule: the item that spoke for the handle had looked and chosen it, and nothing that
should have gone stayed. Looks are rebuilt from the streams. The choice of the rule and the
test are computed again from their words. No learner runs.

Until the first look a rule changes nothing, whatever the seed, so its run must equal that of
today's learner with the same limit up to there.

Some figures exist only in what the learner printed: the errors in each block, the requests,
refusals and silenced passes of each handle, and the machine's time, speed and memory.

Reads the fixed records of one phase and writes nothing. The only argument is the phase. Runs
only the generator built in this checkout.
"""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import csv
from hashlib import md5
import importlib.util
import json
from math import sqrt
from pathlib import Path
import runpy
from statistics import median
import subprocess

spec = importlib.util.spec_from_file_location("fresh_check", "runs/e2-fresh/check.py")
fresh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fresh)
root = fresh.root = Path("runs/e2-copies")
cause, compare, rows = fresh.cause, fresh.compare, fresh.rows
look = runpy.run_path("runs/e2-found/check.py")["rebuild"]
handed, old, rules = "supplied", ("supplied", "found-half", "found-wide"), ("first", "both")
new = tuple(f"{rule}-{limit}" for rule in rules for limit in ("half", "wide"))
fresh.limits.update({arm: fresh.limits[f"found-{arm.split('-')[1]}"] for arm in new})
fresh.found += new
old_grown, old_weighed = fresh.grown, fresh.weighed


def lives(r):
    """Host, admission, removal and speaker of every item there was, replayed in order. Each
    new item takes the first free place after those alive."""
    steps = sorted([(at, 1, host, slot) for at, host, slot, *_ in r["growth"]["events"]]
                   + [(at, 0, host, (born, by)) for at, host, born, by in r.get("removals", [])], key=lambda v: v[:2])
    alive, out = {}, []
    for at, comes, host, more in steps:
        if comes:
            if host in alive or more != len(alive):
                raise ValueError("MISMATCH place of an item")
            alive[host] = life = dict(host=host, born=at, gone=None, by=None, beside=len(alive) + 1)
            out.append(life)
        else:
            born, by = more
            if host not in alive or alive[host]["born"] != born or by not in alive or by == host:
                raise ValueError("MISMATCH removal of an item that is not there")
            alive.pop(host).update(gone=at, by=by)
    if [(v["host"], v["born"]) for v in out if v["gone"] is None] != [(v["host"], v["born"]) for v in r["items"]]:
        raise ValueError("MISMATCH items left")
    return out


def grown(n, r, cap):
    """The counts of runs/e2-fresh/check.py for a learner that may remove items."""
    if "removals" not in r:
        return old_grown(n, r, cap)
    g, every = r["growth"], lives(r)
    if any(e[4] is not None for e in g["events"]) or max((v["beside"] for v in every), default=0) > cap:
        raise ValueError("MISMATCH limit")
    # The items left, as if there had never been others.
    left = {(v["host"], v["born"]) for v in every if v["gone"] is None}
    events = [e for e in g["events"] if (e[1], e[0]) in left]
    alone = dict(g, events=[[at, host, i, *more] for i, (at, host, _, *more) in enumerate(events)], asked=0, refused=0,
                 requests_by_host=[0], refusals_by_host=[0], refusing_checks=0, first_full=None, full_checks=0)
    counts, _ = old_grown(n, dict(r, growth=alone), cap + 1)
    if g["asked"] != sum(g["requests_by_host"]) or g["refused"] != sum(g["refusals_by_host"]):
        raise ValueError("MISMATCH requests by host")
    if g["asked"] != g["refused"] + len(every):
        raise ValueError("MISMATCH requests neither granted nor refused")
    # Removals come before the check of their step, and only then are places counted.
    at_check = lambda t: sum(v["born"] < t and (v["gone"] is None or v["gone"] > t) for v in every)
    changes = sorted({fresh.cadence*-(-t // fresh.cadence) for v in every for t in (v["born"] + 1, v["gone"]) if t is not None})
    ends = [*changes[1:], r["head_updates"] // fresh.cadence * fresh.cadence + fresh.cadence]
    checks = sum((end - start) // fresh.cadence for start, end in zip(changes, ends) if at_check(start) == cap)
    full = next((v["born"] for v in every if v["beside"] == cap), None)
    if (g["first_full"], g["full_checks"]) != (full, checks):
        raise ValueError("MISMATCH full checks")
    if not max(g["refusals_by_host"]) <= g["refusing_checks"] <= g["refused"]:
        raise ValueError("MISMATCH refusing checks")
    # What fresh.read asks of an arm that never removes.
    return counts, dict(asked=g["refused"] + counts["items"], refused=g["refused"], asking_hosts=sum(v > 0 for v in g["requests_by_host"]),
                        refused_hosts=sum(v > 0 for v in g["refusals_by_host"]), full_at=full, full_checks=checks,
                        refusing_checks=g["refusing_checks"])


def weighed(n, arm, r, data):
    """A handle has no creation test while it has an item, and has one again after that."""
    idle = sum(data.count(2*v["host"] + bit, v["born"] + 1, v["gone"] + 1)
               for v in (lives(r) if "removals" in r else []) if v["gone"] is not None for bit in (0, 1))
    return dict(old_weighed(n, arm, dict(r, test_fits=r["test_fits"] + idle), data), test_fits=r["test_fits"])


fresh.grown, fresh.weighed = grown, weighed


def removed(n, r):
    """The rows of removals.csv for one run by host and admission."""
    seen, out = set(), {}
    for v in lives(r):
        part = cause(n, v["host"])
        name = part if part is not None else ("coin", v["host"] // 2)
        if v["gone"] is not None:
            out[v["host"], v["born"]] = dict(
                part=fresh.cause(n, v["host"]) if part is not None else n//8 + v["host"]//2 - n//2,
                kind="coin" if part is None else fresh.kinds(n)[part], removed=v["gone"], speaker=v["by"],
                copy=int(part is not None and cause(n, v["by"]) == part), first=int(name not in seen))
        seen.add(name)
    return out


def life_counts(n, r):
    """The columns of seeds.csv that runs/e2-fresh does not have."""
    every, gone, looks = lives(r), removed(n, r), {}
    for v in r["items"]:
        if v["looked"] is not None and cause(n, v["host"]) is not None:
            looks.setdefault(cause(n, v["host"]), []).append(v["looked"])
    drawers = {cause(n, v["host"]) if cause(n, v["host"]) is not None else ("coin", v["host"]//2) for v in every}
    silenced = r.get("silenced_by_host", [])
    return dict(made=len(every), copies_made=len(every) - len(drawers), removed=len(gone),
                wrongly_removed=sum(v["copy"] == 0 for v in gone.values()), firsts_removed=sum(v["first"] for v in gone.values()),
                most_alive=max((v["beside"] for v in every), default=0), silenced=sum(silenced), silenced_hosts=sum(v > 0 for v in silenced),
                looked_covered=len(looks), all_looked_at=max(map(min, looks.values())) if len(looks) == n//8 + n//4 else None)


def timed(n, r, handed):
    """The row of times.csv for one run: when the last cause got its items, looked and arrived."""
    if r["failed"] is not None:
        return {}
    causes, never = range(n//8 + n//4), 65536*n + 1
    made = {p: min((v["born"] for v in lives(r) if cause(n, v["host"]) == p), default=never) for p in causes}
    looks = {p: sorted((v["looked"], v["born"]) for v in r["items"] if v["looked"] is not None and cause(n, v["host"]) == p) for p in causes}
    last = min(causes, key=lambda p: (-(looks[p][0][0] if looks[p] else never), -made[p], p))
    looked, item = looks[last][0] if looks[last] else (None, None)
    limit = None if handed["T"] is None else 2*handed["T"]
    errors = {b[0]: b[1] for b in r["blocks"]}
    return dict(first_look=min((v["looked"] for v in r["items"] if v["looked"] is not None), default=None), last_cause=last,
                first_item=made[last] if made[last] < never else None, item=item, looked=looked, fine=r["fine"], T=r["T"],
                look_to_fine=r["fine"] - looked if looked is not None and r["fine"] is not None else None,
                limit=limit, error_at_limit=errors.get(limit))


def lawful(rule, n, r, data, group, labels):
    """Every item there is looked when and at what the stream says. Every removal follows the rule, nothing that should have gone is there, and no handle got
    an item while another one spoke for it."""
    every, left = lives(r), {v["host"]: v for v in r["items"]}
    seen = {(v["host"], v["born"]): look(data, dict(host=v["host"], born=v["born"], drawers=n), group, labels) for v in every}
    never = len(data)
    looked = lambda v: seen[v["host"], v["born"]]["looked"] or never
    chose = lambda v, host: host in seen[v["host"], v["born"]].get("selected", ())
    # Only items that stay ever speak.
    speakers = [v for v in every if v["gone"] is None and looked(v) < never]
    for v in every:
        again = seen[v["host"], v["born"]]
        if v["gone"] is None and {k: left[v["host"]].get(k) for k in again} != again:
            raise ValueError("MISMATCH look of an item")
    if rule not in rules:
        return len(every)
    for v in every:
        calls = [s for s in speakers if s is not v and chose(s, v["host"])]
        if any(looked(s) <= v["born"] for s in calls):
            raise ValueError("MISMATCH an item for a handle that was spoken for")
        if rule == "first":
            due = [(looked(s), s["host"]) for s in calls if looked(s) < looked(v)]
        else:
            due = [(looked(v), s["host"]) for s in calls if looked(s) < looked(v) < never and chose(v, s["host"])]
        # Of several speakers under one rule the first to look, under the other the first made.
        if (v["gone"], v["by"]) != ((min(due) if rule == "first" else due[0]) if due else (None, None)):
            raise ValueError(f"MISMATCH removal of {v['host']}")
    return len(every)


def same_start(today, rule):
    """Up to the first look a rule has nothing to go by. Return that step."""
    looks = [v["looked"] for v in today["items"] if v["looked"] is not None]
    at = min(looks, default=today["head_updates"] + 1)
    for own in ([[e for e in r["growth"]["events"] if e[0] < at] for r in (today, rule)],
                [[b for b in (*r["blocks"], *r["after"]) if b[0] + fresh.block < at] for r in (today, rule)]):
        if own[0] != own[1]:
            raise ValueError("MISMATCH before the first look")
    return at


def total(runs):
    out = fresh.total([{k: v for k, v in r.items() if k != "all_looked_at"} for r in runs])
    out["seeds_all_looked"] = sum(r.get("all_looked_at") is not None for r in runs)
    return out


def choose(data):
    """The three lines of the choice, on what each rule did with at most N/2 items."""
    figures = {}
    for rule in rules:
        own = {n: data[n, f"{rule}-half"] for n in (16, 64)}
        both = own[16] + own[64]
        middles = [median(t) if t else None for t in ([r["fine"] for r in own[n] if r["fine"] is not None] for n in (16, 64))]
        figures[rule] = dict(streams=len(both), whole=sum(r["T"] is not None and r.get("all_looked_at") is not None for r in both),
                             wrong=sum(r["wrongly_removed"] for r in both),
                             time=None if None in middles else sqrt(middles[0]*middles[1]))
    a, b = (figures[rule] for rule in rules)
    if a["whole"] != b["whole"]:
        return dict(winner="first" if a["whole"] > b["whole"] else "both", line="whole", figures=figures)
    if a["wrong"] != b["wrong"]:
        return dict(winner="first" if a["wrong"] < b["wrong"] else "both", line="wrong", figures=figures)
    timed = a["time"] is not None and b["time"] is not None and a["time"] <= .95*b["time"]
    return dict(winner="first" if timed else "both", line="time", figures=figures)


def judge(runs):
    """The exit test on the streams of one size, by arm. Ten streams, so more than half is six."""
    if any(len(own) != 10 for own in runs.values()):
        raise ValueError("MISMATCH number of seeds")
    times = {arm: [r["T"] for r in own if r["T"] is not None] for arm, own in runs.items()}
    limit = 2*median(times[handed]) if times[handed] else 0
    out = {}
    for arm in runs.keys() - {handed}:
        whole = sum(r.get("all_looked_at") is not None for r in runs[arm])
        covered, arrived = whole >= 6, len(times[arm]) >= 6 and median(times[arm]) <= limit
        out[arm] = dict(covered=covered, arrived=arrived, met=covered and arrived, streams_covered=whole,
                        arrivals=len(times[arm]), median=median(times[arm]) if times[arm] else None)
    return dict(handed=limit/2 if limit else None, arms=out)


def replay(job):
    """The slow part of one run: its looks and removals from the stream."""
    n, seed, arm = job
    folder = root / phase_of(seed) / f"{n}-{seed}"
    data = fresh.pulls(n, seed, json.loads((folder / "stream.json").read_text()))
    record = json.loads((folder / f"{arm}.json").read_text())
    words = dict(w.split("=", 1) for w in record["command"] if "=" in w)
    # A failed run saw no pull after its last completed one.
    end = record["result"]["failed"]
    data = data if end is None else data[:end+1]
    return n, seed, arm, lawful(arm.split("-")[0], n, record["result"], data, words["group"], int(words["look"]))


def phase_of(seed):
    return "trial" if seed < 20100 else "series"


def main(phase):
    settings = json.loads((root / "settings.json").read_text())
    commands = json.loads(Path("runs/e2-fresh/settings.json").read_text())["commands"]
    series = phase == "series"
    pin, prefix = fresh.pins(Path("reference/expected.txt").read_text()), "" if series else "trial-"
    seeds = range(20231, 20241) if series else range(20031, 20034)
    chosen = json.loads((root / "selection.json").read_text())
    arms = old + (tuple(arm for arm in new if arm.startswith(chosen["winner"])) if series else new)
    data, programs, commits, starts = {}, Counter(), Counter(), []
    times = rows(f"{prefix}times.csv", "drawers", "arm", "seed")
    tables = [rows(f"{prefix}{name}.csv", "drawers", "arm", "seed", *key) for name, key in
              (("items", ["host"]), ("causes", ["part"]), ("removals", ["host", "admitted"]))]
    if {p.name for p in (root / phase).iterdir()} != {f"{n}-{seed}" for n in (16, 64) for seed in seeds}:
        raise ValueError("MISMATCH streams")
    for n in (16, 64):
        for seed in seeds:
            folder, runs = root / phase / f"{n}-{seed}", {}
            stream = json.loads((folder / "stream.json").read_text())
            pulls = fresh.pulls(n, seed, stream)
            if {p.stem for p in folder.iterdir()} != {"stream", *arms}:
                raise ValueError(f"MISMATCH runs of {folder}")
            for arm in arms:
                record = json.loads((folder / f"{arm}.json").read_text())
                rule, _, limit = arm.partition("-")
                words = (fresh.words(n, arm, commands[str(n)]) if arm in old
                         else [*fresh.words(n, f"found-{limit}", commands[str(n)]), f"copies={rule}"])
                if record["command"] != [fresh.generator, str(n), "4", str(seed), str(65536*n), *words] or record["sha256"] != stream["sha256"]:
                    raise ValueError(f"MISMATCH run of {arm} on {n}-{seed}")
                programs[record["program"]] += 1
                commits[record["commit"]] += 1
                r = runs[arm] = record["result"]
                if r["stream_digest"] != md5(pulls).hexdigest():
                    raise ValueError(f"MISMATCH pulls that {arm} read on {n}-{seed}")
                own = fresh.read(n, arm, r, pin[n], pulls)
                own.update(wrongly_removed=sum(v["copy"] == 0 for v in removed(n, r).values()))
                data.setdefault((n, arm), []).append(own)
                compare(times.pop((str(n), arm, str(seed))), timed(n, r, runs[handed]), f"times of {arm} on {n}-{seed}")
                if r["failed"] is None:
                    own.update(life_counts(n, r))
                    if arm in new:
                        own["asked"] = r["growth"]["asked"]
                        starts.append(same_start(runs[f"found-{limit}"], r))
                # A failed run has a row for each removal, and none for its items and causes.
                for table, mine in zip(tables, (*(fresh.listed(n, r) if r["failed"] is None else ({}, {})), removed(n, r)), strict=True):
                    for key, row in mine.items():
                        name = (str(n), arm, str(seed), *map(str, key if isinstance(key, tuple) else (key,)))
                        if name not in table:
                            raise ValueError(f"MISMATCH no row for {name}")
                        text = table.pop(name)
                        text.pop("admitted" if table is tables[2] else "", None)
                        compare(text, row, name)
    if len(programs) != 1 or any(tables) or times:
        raise ValueError("MISMATCH programs or rows of no run")
    by_seed, by_arm = rows(f"{prefix}seeds.csv", "drawers", "arm", "seed"), rows(f"{prefix}table.csv", "drawers", "arm")
    if len(by_seed) != sum(map(len, data.values())) or len(by_arm) != len(data):
        raise ValueError("MISMATCH rows")
    for (n, arm), runs in data.items():
        for seed, own in zip(seeds, runs, strict=True):
            compare(by_seed[str(n), arm, str(seed)], own, f"{arm} on {n}-{seed}")
        compare(by_arm[str(n), arm], total(runs), f"{arm} at {n}")
    ratios = rows(f"{prefix}ratios.csv", "drawers", "grid", "arm", "against")
    if set(ratios) != {(str(n), k, arm, handed) for n in (16, 64) for k in ("T", "fine") for arm in arms if arm != handed}:
        raise ValueError("MISMATCH comparisons")
    for (n, k, arm, other), row in ratios.items():
        compare(row, fresh.beside(data[int(n), arm], data[int(n), other], k), f"{arm} at {n}")
    print("runs, items, removals, tables and ratios agree", dict(programs), dict(commits), flush=True)
    print("first looks", *((min(starts), max(starts)) if starts else ()), flush=True)
    if series:
        for path in (root / "settings.json", root / "selection.json"):
            for commit in commits:
                if subprocess.run(["git", "show", f"{commit}:{path}"], capture_output=True).stdout != path.read_bytes():
                    raise ValueError(f"MISMATCH {path.name} at {commit}")
        again = {str(n): judge({arm: data[n, arm] for arm in arms}) for n in (16, 64)}
        if again != json.loads((root / "verdict.json").read_text()):
            raise ValueError("MISMATCH verdict")
        print("the test agrees", {n: {arm: v["met"] for arm, v in own["arms"].items()} for n, own in again.items()}, flush=True)
    elif settings["choice"]["faster"] != .95 or choose(data) != chosen:
        raise ValueError("MISMATCH choice")
    else:
        print("the choice agrees", chosen["winner"], flush=True)
    jobs = [(n, seed, arm) for n in (64, 16) for seed in seeds for arm in arms]
    with ProcessPoolExecutor(max_workers=2) as pool:
        for *name, count in pool.map(replay, jobs):
            print(*name, count, "items looked, came and went as they should", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=["trial", "series"], default="series")
    main(parser.parse_args().phase)
