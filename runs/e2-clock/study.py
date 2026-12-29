"""The clock of the creation test's own fits, kept or restarted at each admission, at 16 and
64 drawers. Read structured settings, the E2 pins, JSON records and packed pairs. In an
exclusive checkout write fixed paths in runs/e2-clock only. Create missing directories and
files, accept real directories and replace single-link regular files. Refuse links, FIFOs,
devices and other kinds. No path arguments or descriptor paths. Keep inputs and records
unedited.

Each record names the checksum of the program that made it. Resume regenerates streams and
keeps a record only if the program, its command and the stream are the same, whatever commit
built it. Read tables only after full success.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import importlib.util
import json
from math import exp, inf, log, sqrt
from pathlib import Path
import platform
from statistics import mean, median, stdev
import subprocess

spec = importlib.util.spec_from_file_location("found", "runs/e2-found/study.py")
found = importlib.util.module_from_spec(spec)
spec.loader.exec_module(found)
climb, e2, layout = found.climb, found.e2, found.layout
directory, save, git, digest = (e2[k] for k in ("directory", "save", "git", "digest"))
root = climb.root = directory(Path("runs/e2-clock"))
settings = json.loads((root / "settings.json").read_text())
report = {int(n): seeds for n, seeds in settings["report"].items()}
clocks = ("keep", "restart")
block = 10000


def check_seeds(choose, report):
    if (list(choose) != [20031, 20032, 20033]
            or report != {64: list(range(20181, 20191)), 16: list(range(20191, 20201))}):
        raise ValueError("MISMATCH seed separation")


def arms(n, seed):
    """The long arms side by side for the two workers."""
    same = "heads=restart", f"after={settings['after']}"
    return {"keep": found.arm(n, seed, "residual-age", 2*n, *same),
            "restart": found.arm(n, seed, "residual-age", 2*n, "fits=restart", *same),
            "supplied": found.arm(n, seed, "supplied", n//2, *same)}


def batch(phase, n, seed, resume):
    """Every arm of one stream, and the stream."""
    folder = directory(directory(root / phase) / f"{n}-{seed}")
    generate = [e2["exe"], "--generate", str(n), "4", str(seed), str(65536*n)]
    data = subprocess.check_output(generate)
    sha, program = hashlib.sha256(data).hexdigest(), hashlib.sha256(Path(e2["exe"]).read_bytes()).hexdigest()
    if len(data) != 65536*n + 1:
        raise ValueError("MISMATCH length")

    def record(name, command, produce):
        path, key = folder / f"{name}.json", digest([program, command, sha])
        result = e2["reusable"](path, key) if resume else None
        if result is None:
            result = produce()
            save(path, dict(commit=commit, program=program, command=command, inputs=key, sha256=sha,
                            checksum=e2["checksum"](result), result=result))
        return result

    record("stream", generate, lambda: dict(command=generate, sha256=sha, host=e2["host_id"], system=platform.system(),
                                            machine=platform.machine(), ocaml=compiler, precision="float64"))

    def run(job):
        name, command = job
        r = record(name, command, lambda: json.loads(subprocess.check_output(command, input=data)))
        if r["stream_digest"] != hashlib.md5(data).hexdigest():
            raise ValueError("MISMATCH stream digest")
        print(n, seed, name, r["processor_seconds"], r["failed"], flush=True)
        return name, r

    with ThreadPoolExecutor(max_workers=2) as pool:
        return dict(pool.map(run, arms(n, seed).items())), data


def admissions(r):
    """The handles, slots and shares at each step with an admission, in order."""
    steps = {}
    for at, host, slot, share, _ in r["growth"]["events"]:
        steps.setdefault(at, []).append((host, slot, share))
    return steps


def split(keep, restart):
    """The first step at which the clocks admit different items. The first admission of all
    must agree with its shares. Until the split heads and items must agree to the last digit."""
    a, b = admissions(keep), admissions(restart)
    first = min([*a, *b], default=None)
    if first is not None and a.get(first) != b.get(first):
        raise ValueError("MISMATCH first admission")

    def items(steps, at):
        return [v[:2] for v in steps.get(at, [])]

    at = min((at for at in {*a, *b} if items(a, at) != items(b, at)), default=inf)

    def early(r):
        blocks = [[b for b in part if b[0] + block <= at] for part in (r["blocks"], r["after"], [r["final"]])]
        return blocks, [r["items"], r["selection"]] if at == inf else None

    if early(keep) != early(restart):
        raise ValueError("MISMATCH early change")
    if first is None and e2["checksum"](keep) != e2["checksum"](restart):
        raise ValueError("MISMATCH clocks without an admission")
    return None if at == inf else at


def plain(result):
    """What a learner did, whatever compiler built it."""
    return e2["checksum"]({k: v for k, v in result.items() if k != "ocaml"})


def anchor(n, seed, runs):
    """Today's clock and supply repeat the restarted heads of the study before."""
    for name, old in (("keep", "found-restart"), ("supplied", "supplied-restart")):
        record = json.loads(Path(f"runs/e2-heads/choose/{n}-{seed}/{old}.json").read_text())
        if plain(runs[name]) != plain(record["result"]):
            raise ValueError(f"MISMATCH record of {old} on {n}-{seed}")


def labels(data, host, after, until):
    """Pulls of one handle after one step and up to another."""
    return sum(data.count(2*host+obs, after+1, until+1) for obs in (0, 1))


def match_rows(data, r):
    """For each admitted item, its candidate's labels since the last step with an admission and
    since the start. With those of the handles never admitted they make up all matches."""
    rows, before = {}, 0
    for at, own in admissions(r).items():
        for host, *_ in own:
            rows[host] = dict(since=labels(data, host, before, at), matches=labels(data, host, 0, at))
        before = at
    if r["test_fits"]:
        waiting = {v[0] for v in r["growth"]["remaining"]}
        total = sum(v["matches"] for v in rows.values()) + sum(labels(data, h, 0, len(data)-1) for h in waiting)
        if total != r["test_fits"]:
            raise ValueError("MISMATCH matches")
    return rows


def seed_row(n, seed, name, r, items, causes, at):
    out = found.seed_row(n, seed, name, r, items, causes)
    if r["failed"] is not None:
        return out
    # The latest cause found says nothing about one never found, so give no time then.
    del out["last_cause"]
    firsts = [c["admitted"] for c in causes]
    looks = [min((v["looked"] for v in items if v["part"] == c["part"] and v["looked"] is not None), default=None)
             for c in causes]
    checks = [b[0] for b in r["blocks"] if b[0] % 1000 == 0 and (b[0]//1000).bit_count() == 1]
    steps = sorted({v["admitted"] for v in items if v["admitted"] > 0})
    noise = [b[4] for b in r["after"] if b[0] in steps]
    out.update(split=at, copies=sum(v["copy"] for v in items if v["kind"] != "coin"),
               all_found=None if None in firsts else max(firsts), all_looked=None if None in looks else max(looks),
               looked_by_half=sum(v is not None and v <= checks[-2] for v in looks),
               steps=len(steps), first_step=min(steps, default=None), last_step=max(steps, default=None),
               gap=median(b-a for a, b in zip(steps, steps[1:])) if len(steps) > 1 else None,
               matches=r["test_fits"], since=mean(v["since"] for v in items) if steps else None,
               second_half=r["selection"], admitted_coin=mean(noise) if noise else None)
    return out


totals = ("copies", "looked_by_half")


def summarise(rows):
    out = found.summarise(rows)
    if not out["failed"]:
        out.update({k: sum(r[k] for r in rows) for k in totals})
        for k in ("arrival", "fine"):
            times = [r[k] for r in rows if r[k] is not None]
            out[f"median_{k}"] = median(times) if times else None
    return out


measures = ("all_found", "all_looked", "steps", "last_step", "gap", "copies", "missing", "coin_items", "since", "matches",
            "arrival", "fine", "D", "second_half", "convention", "sticking", "coin", "admitted_coin", "least_trained")


def difference_rows(n, rows):
    """Restart less keep on each stream, with the standard error of the mean."""
    for k in measures:
        keep, restart = ({r["seed"]: r.get(k) for r in rows if (r["drawers"], r["arm"]) == (n, name)} for name in clocks)
        pairs = [(keep[s], restart[s]) for s in keep if keep[s] is not None and restart[s] is not None]
        change = [b-a for a, b in pairs]
        yield dict(drawers=n, measure=k, pairs=len(pairs), keep=mean(a for a, _ in pairs) if pairs else None,
                   restart=mean(b for _, b in pairs) if pairs else None, difference=mean(change) if pairs else None,
                   error=stdev(change)/sqrt(len(change)) if len(pairs) > 1 else None,
                   lower=sum(v < 0 for v in change), equal=change.count(0), higher=sum(v > 0 for v in change))


def ratio_rows(n, rows):
    """How long found items take beside supplied ones, on both grids."""
    for name in clocks:
        for grid in ("arrival", "fine"):
            a, b = ({r["seed"]: r[grid] for r in rows if (r["drawers"], r["arm"]) == (n, arm) and r.get(grid) is not None}
                    for arm in (name, "supplied"))
            medians, joint, low, middle, high = layout["ratio"](a, b)
            yield dict(drawers=n, arm=name, grid=grid, found_arrivals=len(a), supplied_arrivals=len(b),
                       ratio_of_medians=medians, joint=joint, low=low, median=middle, high=high,
                       within_twice=sum(a[s] <= 2*b[s] for s in a.keys() & b.keys()))


def verdict(rows):
    """The decision of settings.json over the seed rows of both sizes."""
    margin, sizes = settings["margin"], (16, 64)
    arm = {(n, name): sorted((r for r in rows if (r["drawers"], r["arm"]) == (n, name)), key=lambda r: r["seed"])
           for n in sizes for name in settings["arms"]}
    table = {k: summarise(own) for k, own in arm.items()}
    if any(table[n, name]["failed"] for n in sizes for name in ("keep", "supplied")):
        raise ValueError("MISMATCH failed baseline")
    if any(table[n, "restart"]["failed"] for n in sizes):
        return dict(winner="keep", checks=dict(runs=False))
    pairs = {n: list(zip(arm[n, "keep"], arm[n, "restart"], strict=True)) for n in sizes}
    if any(a["seed"] != b["seed"] for own in pairs.values() for a, b in own):
        raise ValueError("MISMATCH pairs")

    def ends(n, r):
        return 65536*n if r["fine"] is None else r["fine"]

    def both(ratios):
        return sqrt(ratios[16]*ratios[64])

    def more_lower(value):
        signs = [(value(n, b) < value(n, a)) - (value(n, b) > value(n, a)) for n, own in pairs.items() for a, b in own]
        return sum(signs) > 0

    def no_later(n):
        new, old, supply = (table[n, name]["median_arrival"] for name in ("restart", "keep", "supplied"))
        return new is not None and (old is None or new <= old) and supply is not None and new <= 2*supply

    def no_more(*keys, least=False):
        return all(table[n, b][k] <= table[n, a][k] for n in sizes for k in keys
                   for a, b in [clocks[::-1] if least else clocks])

    error = {n: table[n, "restart"]["D"]/table[n, "keep"]["D"] for n in sizes}
    gains = dict(arrival={n: exp(mean(log(ends(n, b)/ends(n, a)) for a, b in own)) for n, own in pairs.items()},
                 copies={n: max(1, table[n, "restart"]["copies"])/max(1, table[n, "keep"]["copies"]) for n in sizes})
    clear = {k: both(gains[k]) <= 1 - margin and max(gains[k].values()) <= 1 + margin and more_lower(value) and both(gains[other]) <= 1 + margin
             for k, other, value in (("arrival", "copies", ends), ("copies", "arrival", lambda _, r: r["copies"]))}
    checks = dict(
        runs=True,
        conditions=all(climb.verdict(n, table[n, name])["all_met"] for n in sizes for name in ("restart", "supplied")),
        causes=no_more("missing"), coins=no_more("coin_items"),
        arrivals=no_more("arrivals", "fine_arrivals", least=True), no_later=all(map(no_later, sizes)),
        error=both(error) <= 1 and max(error.values()) <= 1 + margin, gain=any(clear.values()))
    return dict(winner="restart" if all(checks.values()) else "keep", checks=checks, clear=clear, error=error,
                gains=gains, overall=dict(error=both(error), **{k: both(v) for k, v in gains.items()}))


def tables(prefix, runs):
    items, causes, rows, table = [], [], [], []
    for n in dict.fromkeys(n for n, _ in runs):
        for name in settings["arms"]:
            group = []
            for seed, (own_runs, matches, at) in ((s, v) for (m, s), v in runs.items() if m == n):
                r = own_runs[name]
                done = r["failed"] is None
                own = found.item_rows(n, seed, name, r) if done else []
                for v in own:
                    v.update(matches[name].get(v["host"], {}))
                parts = found.cause_rows(n, seed, name, r, own) if done else []
                group.append(seed_row(n, seed, name, r, own, parts, at if name in clocks else None))
                items += own
                causes += parts
            rows += group
            table.append(summarise(group))
    sizes = list(dict.fromkeys(r["drawers"] for r in rows))
    for name, content in (("items", items), ("causes", causes), ("seeds", rows), ("table", table),
                          ("differences", [d for n in sizes for d in difference_rows(n, rows)]),
                          ("ratios", [d for n in sizes for d in ratio_rows(n, rows)])):
        climb.write(f"{prefix}{name}.csv", content)
    save(root / f"{prefix}verdict.json", verdict(rows))


def main():
    global commit, compiler
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=["choose", "report"], required=True)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--drawers", type=int, choices=[16, 64], help="run only this size and write no table")
    parser.add_argument("--seeds", type=int, nargs="+", help="run only these seeds and write no table")
    args = parser.parse_args()
    check_seeds(settings["choose"], report)
    choosing = args.phase == "choose"
    sizes = {n: settings["choose"] for n in report} if choosing else report
    sizes = {n: seeds for n, seeds in sizes.items() if args.drawers in (None, n)}
    if args.seeds and not set(args.seeds) <= {s for seeds in sizes.values() for s in seeds}:
        parser.error("seed outside phase")
    inputs = ["lib", "bin/e2.ml", "bin/dune", "dune-project", "runs/e2/study.py", "runs/e2/tables.py",
              "runs/e2/settings.json", "runs/e1-items/table.py", "runs/e2-supplied/study.py",
              "runs/e2-recovery/study.py", "runs/e2-recovery/settings.json", "runs/e2-climb/study.py",
              "runs/e2-climb/settings.json", "runs/e2-climb/selection.json", "runs/e2-grouping/selection.json",
              "runs/e2-found/study.py", "runs/e2-found/settings.json", "reference/expected.txt",
              *(str(root / p) for p in ("study.py", "settings.json", "regenerate.sh"))]
    if git("status", "--porcelain", "--", *inputs):
        parser.error("commit inputs first")
    commit = git("rev-parse", "HEAD")
    compiler = subprocess.check_output(["ocamlc", "-version"], text=True).strip()
    runs = {}
    for n, seeds in sizes.items():
        for seed in seeds:
            if args.seeds and seed not in args.seeds:
                continue
            own, data = batch(args.phase, n, seed, args.resume)
            if choosing:
                anchor(n, seed, own)
            done = all(own[name]["failed"] is None for name in clocks)
            matches = {name: match_rows(data, r) if r["failed"] is None else {} for name, r in own.items()}
            runs[n, seed] = own, matches, split(own["keep"], own["restart"]) if done else None
    if not args.drawers and not args.seeds:
        tables("choose-" if choosing else "", runs)


if __name__ == "__main__":
    main()
