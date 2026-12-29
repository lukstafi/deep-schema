"""Check the records and tables in runs/e2-fresh without study.py or tables.py. From the saved
blocks, events and errors compute again every arrival, median, error, item count, copy, cause,
refusal, weight, ratio and verdict, and compare them with the tables. Make each stream again
and compare its digest. Rebuild every item's look with runs/e2-found/check.py. No learner runs.

Two things here follow from how the learner works, whatever the seed. An item is never removed,
so the arm with the smaller limit must be the other one cut short, with the same items and the
same errors to the last digit until the limit bites. And each request for an item is granted or
refused.

In the series, settings.json must have been the same at every record's commit as it is now.

Reads the fixed records of one phase and writes nothing. The only argument is the phase. Runs
only the generator built in this checkout.
"""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import csv
import hashlib
import json
from math import isclose, log
from pathlib import Path
import runpy
from statistics import mean, median, quantiles
import subprocess

root = Path("runs/e2-fresh")
clock = runpy.run_path("runs/e2-clock/check.py")
heads = runpy.run_path("runs/e2-heads/check.py")
cause, pulls, rebuild, generator = (clock[k] for k in ("cause", "pulls", "rebuild", "generator"))
arrives, doubling, pins = (heads[k] for k in ("arrives", "doubling", "pins"))
handed, found, cells = "supplied", ("found-half", "found-wide"), ("trace", "gru")
arms = (handed, *found, *cells, "oracle")
limits = {"found-half": lambda n: n//2, "found-wide": lambda n: 2*n, handed: lambda n: n//2}
block = 10000


def looks(folder):
    return rebuild(folder)


def kinds(n):
    """Causes first, then coins, in the order in which a block lists its errors."""
    return ["convention"]*(n//8) + ["sticking"]*(n//4) + ["coin"]*(n//4)


def words(n, arm, commands):
    """What must be true of a command, whatever settings.json says."""
    source, mode, cap, *_ = own = commands[arm].split()
    first = {handed: ("supplied", "fixed"), "found-half": ("residual-age", "parallel"), "found-wide": ("residual-age", "parallel")}
    if (source, mode) != first.get(arm, (arm, "fixed")) or int(cap) != limits.get(arm, limits[handed])(n):
        raise ValueError(f"MISMATCH command of {arm}")
    if arm in found and own[:2] + own[3:] != [w for i, w in enumerate(commands["found-wide"].split()) if i != 2]:
        raise ValueError("MISMATCH the found arms differ in more than the limit")
    return own


def cut_short(half, wide, cap):
    """The two found arms up to the step at which the smaller limit first turns an item away."""
    if None in (half["final"], wide["final"]) or half["failed"] is not None or wide["failed"] is not None:
        return None
    events, more = (r["growth"]["events"] for r in (half, wide))
    if events != more[:cap] or half["items"] != wide["items"][:cap]:
        raise ValueError("MISMATCH items under the smaller limit")
    shared = {host for _, host, *_ in events}
    if half["final"][7] != [v for v in wide["final"][7] if v[0] in shared]:
        raise ValueError("MISMATCH errors of the shared items")
    at = more[cap][0] if len(more) > cap else None
    early = [[b for b in (*r["blocks"], *r["after"], r["final"]) if at is None or b[0] + block <= at] for r in (half, wide)]
    if early[0] != early[1] or (at is None and half["selection"] != wide["selection"]):
        raise ValueError("MISMATCH blocks before the smaller limit binds")
    return at


def grown(n, r, cap):
    """Items, copies, causes and refusals from the events alone."""
    g, hosts, first, coins = r["growth"], set(), {}, 0
    for at, host, slot, _, removed in g["events"]:
        if removed is not None or host in hosts or slot != len(hosts):
            raise ValueError("MISMATCH an item was removed or came twice")
        hosts.add(host)
        part = cause(n, host)
        coins += part is None
        if part is not None:
            first.setdefault(part, []).append(at)
    if g["asked"] != sum(g["requests_by_host"]) or g["refused"] != sum(g["refusals_by_host"]):
        raise ValueError("MISMATCH requests by host")
    if len(hosts) > cap or (g["refused"] and len(hosts) < cap):
        raise ValueError("MISMATCH limit")
    of = kinds(n)
    copies = {k: sum(len(v) - 1 for p, v in first.items() if of[p] == k) for k in ("convention", "sticking")}
    out = dict(items=len(hosts), coin_items=coins, copies=sum(copies.values()), convention_copies=copies["convention"],
               sticking_copies=copies["sticking"], covered=len(first), missed=n//8 + n//4 - len(first),
               convention_covered=sum(of[p] == "convention" for p in first), sticking_covered=sum(of[p] == "sticking" for p in first),
               all_covered_at=max(v[0] for v in first.values()) if len(first) == n//8 + n//4 else None)
    if out["items"] != sum(out[k] for k in ("coin_items", "copies", "covered")):
        raise ValueError("MISMATCH item count")
    return out, dict(asked=g["asked"], refused=g["refused"], asking_hosts=sum(v > 0 for v in g["requests_by_host"]),
                     refused_hosts=sum(v > 0 for v in g["refusals_by_host"]),
                     full_at=g["events"][-1][0] if len(hosts) == cap else None)


def read(n, arm, r, pin):
    """One run's figures. A failed one has only its missing arrivals."""
    out = dict(failed_at=r["failed"], T=None, fine=None)
    if r["failed"] is not None:
        if (r["T"], r["fine"]) != (None, None):
            raise ValueError("MISMATCH arrival of a failed run")
        return out
    out.update(T=arrives(doubling(r["blocks"]), pin), fine=arrives(r["blocks"], pin))
    if (out["T"], out["fine"]) != (r["T"], r["fine"]):
        raise ValueError("MISMATCH arrival")
    if r["final"][0] != 65536*n - block or r["head_updates"] != 65536*n:
        raise ValueError("MISMATCH length")
    errors = {k: [d for d, kind in zip(r["final"][6], kinds(n), strict=True) if kind == k] for k in ("convention", "sticking", "coin")}
    out.update(D=r["final"][1], below=int(r["final"][1] < pin), second_half=r["selection"], **{k: mean(v) for k, v in errors.items()})
    # Half the handles follow conventions, a quarter stick and a quarter are coins.
    if not isclose(out["D"], out["convention"]/2 + out["sticking"]/4 + out["coin"]/4, rel_tol=1e-9):
        raise ValueError("MISMATCH errors by kind")
    out.update((k, r[k]) for k in ("head_weights", "source_weights", "source_reserved", "test_initial", "test_weights",
                                   "head_reserved", "head_auxiliary", "source_auxiliary", "head_updates", "source_updates",
                                   "test_fits", "processor_seconds", "steps_per_second", "peak_heap_bytes"))
    inputs = n//2 if arm in cells else n//8 + n//4
    if arm in limits:
        counts, asked = grown(n, r, limits[arm](n))
        out.update(counts)
        inputs = counts["items"]
        if arm in found:
            out.update(asked)
            if asked["asked"] != asked["refused"] + counts["items"]:
                raise ValueError("MISMATCH requests neither granted nor refused")
        elif (counts["covered"], counts["copies"], counts["coin_items"], counts["all_covered_at"]) != (n//8 + n//4, 0, 0, 0):
            raise ValueError("MISMATCH handed items")
        out.update(unlooked=sum(v["looked"] is None for v in r["items"]),
                   pulls_missed=sum(len({*v["true"]} - {*v["selected"]}) for v in r["items"] if "selected" in v),
                   pulls_added=sum(len({*v["selected"]} - {*v["true"]}) for v in r["items"] if "selected" in v))
    if out["head_weights"] != (inputs + 1)*2*n:
        raise ValueError("MISMATCH head weights")
    return out


def spread(times):
    return [None]*3 if not times else times*3 if len(times) == 1 else quantiles(times, n=4, method="inclusive")


def total(runs):
    """The row of table.csv for one arm at one size."""
    out = dict(seeds=len(runs), failed=sum(r["failed_at"] is not None for r in runs))
    for k in ("T", "fine"):
        times = sorted(r[k] for r in runs if r[k] is not None)
        out[f"{k}_arrivals"] = len(times)
        for prefix, values in ((k, times), (f"{k}_log", [log(t) for t in times])):
            out.update(zip((f"{prefix}_low", f"{prefix}_median", f"{prefix}_high"), spread(values)))
    if out["failed"]:
        return out
    # A time that some streams lack has no mean, and the table leaves it out.
    out.update({k: mean(r[k] for r in runs) for k in runs[0]
                if k not in ("failed_at", "T", "fine", "below", "all_covered_at", "full_at")})
    out.update(below=sum(r["below"] for r in runs), D_min=min(r["D"] for r in runs), D_max=max(r["D"] for r in runs))
    if "items" in runs[0]:
        out.update(items_min=min(r["items"] for r in runs), items_max=max(r["items"] for r in runs),
                   seeds_all_covered=sum(r["missed"] == 0 for r in runs))
    if "refused" in runs[0]:
        out.update(seeds_full=sum(r["full_at"] is not None for r in runs), seeds_refusing=sum(r["refused"] > 0 for r in runs))
    return out


def listed(n, r):
    """The rows of items.csv and causes.csv for one run, by host and by cause."""
    errors, owned = {v[0]: v[3] for v in r["final"][7]}, {}
    for v in sorted(r["items"], key=lambda v: v["born"]):
        # A coin's two handles count as one part too, numbered after the causes.
        part = cause(n, v["host"])
        owned.setdefault(n//8 + v["host"]//2 - n//2 if part is None else part, []).append(v)
    items = {v["host"]: dict(admitted=v["born"], looked=v["looked"], watched=v["watched"], trained=v["trained"], part=part,
                             error=errors[v["host"]], copy=int(i > 0)) for part, own in owned.items() for i, v in enumerate(own)}
    causes = {}
    for part in range(n//8 + n//4):
        own = owned.get(part, [])
        causes[part] = dict(items=len(own), admitted=own[0]["born"] if own else None, head=r["final"][6][part],
                            item=min((errors[v["host"]] for v in own), default=None))
    return items, causes


def beside(a, b, k):
    """How long one list of streams takes beside another, on the same seeds."""
    own, other = ([r[k] for r in runs if r[k] is not None] for runs in (a, b))
    both = [(x[k], y[k]) for x, y in zip(a, b, strict=True) if x[k] is not None and y[k] is not None]
    low, middle, high = spread([x/y for x, y in both])
    return dict(arrivals=len(own), against_arrivals=len(other), ratio_of_medians=median(own)/median(other) if own and other else None,
                joint=len(both), low=low, median=middle, high=high, within_twice=sum(x <= 2*y for x, y in both))


def judge(times):
    """The maintainer's rule on the arrivals of each arm at one size, None for a miss. Written
    from the rule's words with its own numbers, to be compared with the ones in settings.json."""
    if any(len(v) != 30 for v in times.values()):
        raise ValueError("MISMATCH number of seeds")
    hits = {arm: sorted(t for t in v if t is not None) for arm, v in times.items()}
    # Fifteen of thirty is neither most arriving nor most missing.
    state = {arm: "arrive" if len(v) >= 16 else "miss" if len(v) <= 14 else "split" for arm, v in hits.items()}
    late = {arm: bool(v) and bool(hits[handed]) and median(v) > 2*median(hits[handed]) for arm, v in hits.items()}
    limit = {"found-half": "finding with at most N/2 items", "found-wide": "finding with at most 2N items"}
    if state[handed] != "arrive":
        beaten = state[handed] == "miss" and "arrive" in (state["trace"], state["gru"])
        out = dict(keeping="fails" if beaten else "no verdict", **{name: "undecided" for name in limit.values()})
    else:
        beaten = any(state[c] == "arrive" and not late[c] for c in cells)
        out = dict(keeping="fails" if beaten else "holds")
        for arm, name in limit.items():
            out[name] = "fails" if state[arm] == "miss" or late[arm] else dict(arrive="holds", split="no verdict")[state[arm]]
    return dict(out, arrivals={arm: len(v) for arm, v in hits.items()}, medians={arm: median(v) if v else None for arm, v in hits.items()})


def same(value, text):
    """A figure against its text in a table, where a mean may differ in its last digits."""
    if value is None or text == "":
        return value is None and text == ""
    return isclose(float(value), float(text), rel_tol=1e-12, abs_tol=1e-300)


def compare(row, own, where):
    for k, v in own.items():
        if not same(v, row[k]):
            raise ValueError(f"MISMATCH {k} of {where}")


def rows(name, *keys):
    with open(root / name, newline="") as f:
        out = list(csv.DictReader(f))
    by = {tuple(r[k] for k in keys): r for r in out}
    if len(by) != len(out):
        raise ValueError(f"MISMATCH {name} has a row twice")
    return by


def take(table, run, own):
    """Compare the rows of one run and remove them. Whatever is left at the end is no run's."""
    for key, row in own.items():
        name = (*run, str(key))
        if name not in table:
            raise ValueError(f"MISMATCH no row for {name}")
        compare(table.pop(name), row, name)


def prefix_run(path, words, data):
    """A trial run of a cell on the first pulls only."""
    record, steps = json.loads(path.read_text()), 524288
    if (record["command"] != [generator, "64", "4", "20031", str(steps), *words]
            or record["sha256"] != hashlib.sha256(data[:steps+1]).hexdigest()
            or record["result"]["stream_digest"] != hashlib.md5(data[:steps+1]).hexdigest()):
        raise ValueError(f"MISMATCH shortened run {path}")


def frozen(commits):
    """The rule, arms and seeds were what they are now when each run started."""
    now = (root / "settings.json").read_bytes()
    for commit in commits:
        if subprocess.run(["git", "show", f"{commit}:{root}/settings.json"], capture_output=True).stdout != now:
            raise ValueError(f"MISMATCH settings at {commit}")


def main(phase):
    settings, series = json.loads((root / "settings.json").read_text()), phase == "series"
    pin, prefix = pins(Path("reference/expected.txt").read_text()), "" if series else "trial-"
    seeds = range(20201, 20231) if series else range(20031, 20034)
    data, programs, commits, folders, cut = {}, Counter(), Counter(), [], {16: [], 64: []}
    tables = [rows(f"{prefix}{name}.csv", "drawers", "arm", "seed", key) for name, key in (("items", "host"), ("causes", "part"))]
    for n in cut:
        for seed in seeds:
            folder = root / phase / f"{n}-{seed}"
            folders.append(folder)
            stream = json.loads((folder / "stream.json").read_text())
            stream_of = pulls(n, seed, stream)
            full = [generator, str(n), "4", str(seed), str(65536*n)]
            runs = {}
            for arm in arms:
                if not series and n == 64 and arm in cells:
                    if seed == seeds[0]:
                        prefix_run(folder / f"{arm}.json", words(n, arm, settings["commands"]["64"]), stream_of)
                    continue
                record = json.loads((folder / f"{arm}.json").read_text())
                if record["command"] != [*full, *words(n, arm, settings["commands"][str(n)])] or record["sha256"] != stream["sha256"]:
                    raise ValueError(f"MISMATCH run of {arm} on {n}-{seed}")
                programs[record["program"]] += 1
                commits[record["commit"]] += 1
                runs[arm] = record["result"]
                data.setdefault((n, arm), []).append(read(n, arm, record["result"], pin[n]))
                if arm in limits and record["result"]["failed"] is None:
                    for table, own in zip(tables, listed(n, record["result"]), strict=True):
                        take(table, (str(n), arm, str(seed)), own)
            cut[n].append(cut_short(runs["found-half"], runs["found-wide"], n//2))
    if len(programs) != 1:
        raise ValueError("MISMATCH programs")
    if series:
        frozen(commits)
    if any(tables):
        raise ValueError("MISMATCH rows of no run")
    by_seed, by_arm = rows(f"{prefix}seeds.csv", "drawers", "arm", "seed"), rows(f"{prefix}table.csv", "drawers", "arm")
    if len(by_seed) != sum(map(len, data.values())) or len(by_arm) != len(data):
        raise ValueError("MISMATCH rows")
    for (n, arm), runs in data.items():
        for seed, own in zip(seeds, runs, strict=True):
            compare(by_seed[str(n), arm, str(seed)], own, f"{arm} on {n}-{seed}")
        compare(by_arm[str(n), arm], total(runs), f"{arm} at {n}")
    ratios = rows(f"{prefix}ratios.csv", "drawers", "grid", "arm", "against")
    pairs = [(arm, handed) for arm in found] + [(cell, arm) for cell in cells for arm in (handed, *found)]
    if set(ratios) != {(str(n), k, *pair) for n in cut for k in ("T", "fine") for pair in pairs}:
        raise ValueError("MISMATCH comparisons")
    for (n, k, arm, other), row in ratios.items():
        a, b = (data.get((int(n), own), [{k: None}]*len(seeds)) for own in (arm, other))
        compare(row, beside(a, b, k), f"{arm} against {other} at {n}")
    print("streams, runs, items, tables and ratios agree", dict(programs), dict(commits), flush=True)
    print("step at which the smaller limit first turned an item away", cut, flush=True)
    if series:
        again = {str(n): judge({arm: [r["T"] for r in data[n, arm]] for arm in arms}) for n in cut}
        if again != json.loads((root / "verdict.json").read_text()):
            raise ValueError("MISMATCH verdict")
        print("verdicts agree", {n: {k: v for k, v in own.items() if isinstance(v, str)} for n, own in again.items()}, flush=True)
    with ProcessPoolExecutor(max_workers=2) as pool:
        for name, count in pool.map(looks, folders):
            if not count:
                raise ValueError(f"MISMATCH {name} has no items")
            print(name, count, "items agree", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=["trial", "series"], default="series")
    main(parser.parse_args().phase)
