"""How the heads' steps behave when an item comes late, at 16 and 64 drawers. Read
structured settings, the E2 pins, JSON records and packed pairs. In an exclusive checkout
write fixed paths in runs/e2-heads only. Create missing directories and files, accept real
directories and replace single-link regular files. Refuse links, FIFOs, devices and other
kinds. No path arguments or descriptor paths. Keep inputs and records unedited. Resume
regenerates streams and repeats incomplete or mismatched jobs. Read tables only after full
success.
"""
import argparse
from collections import Counter
import importlib.util
import json
from math import sqrt
from pathlib import Path
from statistics import mean, median
import subprocess

spec = importlib.util.spec_from_file_location("found", "runs/e2-found/study.py")
found = importlib.util.module_from_spec(spec)
spec.loader.exec_module(found)
climb, e2, layout = found.climb, found.e2, found.layout
directory, save, git, digest = (e2[k] for k in ("directory", "save", "git", "digest"))
# The runner, the arms and the tables of the found items serve here with this folder.
history = found.root
root = climb.root = directory(Path("runs/e2-heads"))
settings = json.loads((root / "settings.json").read_text())
selection = root / "selection.json"
report = {int(n): seeds for n, seeds in settings["report"].items()}
candidates = [r for r in settings["rules"] if r != "today"]
sources = {"found": "residual-age", "supplied": "supplied"}
block = 10000


def check_seeds(choose, report):
    if (list(choose) != [20031, 20032, 20033]
            or report != {64: list(range(20161, 20171)), 16: list(range(20171, 20181))}):
        raise ValueError("MISMATCH seed separation")


def arms(n, seed, rules):
    """Every rule on both sources, the long arms side by side for the two workers."""
    return {f"{name}-{rule}": found.arm(n, seed, source, 2*n if name == "found" else n//2,
                                        *([] if rule == "today" else [f"heads={rule}"]), f"after={settings['after']}")
            for name, source in sources.items() for rule in rules}


def plain(result, *but):
    """What a learner did, whatever compiler built it. The older records score no block after
    a change."""
    return e2["checksum"]({k: v for k, v in result.items() if k not in ("ocaml", "after", *but)})


def first_change(rule, r):
    """The first step at which the rule can have changed a head."""
    if rule == "restart":
        steps = [at for at, *_ in r["growth"]["events"] if at > 0]
    else:
        steps = [v["looked"] for v in r["items"] if v["looked"] is not None]
    return min(steps, default=float("inf"))


def same(runs):
    """Heads never reach the items or the creation test, and no rule acts before its time."""
    def items(r):
        blocks = [*r["blocks"], r["final"]]
        return ([r[k] for k in ("growth", "items", "source_updates", "test_fits")],
                [(b[0], b[7]) for b in blocks])

    for name, r in runs.items():
        source, rule = name.split("-")
        today = runs[f"{source}-today"]
        if rule == "today" or r["failed"] is not None or today["failed"] is not None:
            continue
        if items(r) != items(today):
            raise ValueError(f"MISMATCH items under {name}")
        start = first_change(rule, r)
        before, old = ([b for b in x["blocks"] if b[0] + block <= start] for x in (r, today))
        if before != old:
            raise ValueError(f"MISMATCH early change under {name}")
        # A clock for each weight takes room even where it never starts again.
        if start == float("inf") and plain(r, "head_auxiliary") != plain(today, "head_auxiliary"):
            raise ValueError(f"MISMATCH idle rule {name}")


def anchor(n, seed, runs):
    """The arms that the study of the found items ran on these seeds repeat its records."""
    for name, old in (("found-today", "found-new"), ("found-restart", "restart"), ("supplied-today", "supplied-new")):
        record = json.loads((history / "pilot" / f"{n}-{seed}" / f"{old}.json").read_text())
        if plain(runs[name]) != plain(record["result"]):
            raise ValueError(f"MISMATCH record of {old} on {n}-{seed}")


def after_rows(n, seed, name, r):
    """One row for each block scored right after an admission or a look."""
    admitted = Counter(at for at, *_ in r["growth"]["events"] if at > 0)
    looked = Counter(v["looked"] for v in r["items"] if v["looked"] is not None)
    changes = sorted(admitted.keys() | looked.keys())
    whole = [at for at in changes if at + block <= 65536*n]
    if [b[0] for b in r["after"]] != whole:
        raise ValueError(f"MISMATCH blocks after changes in {name}")
    return [dict(drawers=n, seed=seed, arm=name, at=at, admitted=admitted[at], looked=looked[at],
                 others=sum(at < c < at + block for c in changes),
                 D=d, convention=convention, sticking=sticking, coin=coin)
            for at, d, convention, sticking, coin in r["after"]]


def seed_row(n, seed, name, r, causes, items, after):
    out = found.seed_row(n, seed, name, r, items, causes)
    if r["failed"] is None:
        out["second_half"] = r["selection"]
        for kind in ("admitted", "looked"):
            own = [b for b in after if b[kind]]
            out[f"blocks_{kind}"] = len(own)
            for k in ("D", "coin"):
                out[f"{kind}_{k}"] = mean(b[k] for b in own) if own else None
    return out


def summarise(rows):
    out = found.summarise(rows)
    if not out["failed"]:
        for k in ("arrival", "fine"):
            times = [r[k] for r in rows if r[k] is not None]
            out[f"median_{k}"] = median(times) if times else None
    return out


def ratio_rows(n, rule, rows):
    """How long found items take beside supplied ones under the same rule, on both grids."""
    for grid in ("arrival", "fine"):
        a, b = ({r["seed"]: r.get(grid) for r in rows if r["drawers"] == n and r["arm"] == f"{source}-{rule}"
                 and r.get(grid) is not None} for source in sources)
        medians, joint, low, middle, high = layout["ratio"](a, b)
        yield dict(drawers=n, rule=rule, grid=grid, found_arrivals=len(a), supplied_arrivals=len(b),
                   ratio_of_medians=medians, joint=joint, low=low, median=middle, high=high,
                   within_twice=sum(a[s] <= 2*b[s] for s in a.keys() & b.keys()))


def verdict(n, table, rule):
    """What the settings call a pass, for one rule at one size."""
    def arm(source, rule):
        return next(s for s in table if s["drawers"] == n and s["arm"] == f"{source}-{rule}")

    # A failed run has no arrival, which is not the same as arriving never.
    if arm("supplied", "today")["failed"]:
        raise ValueError("MISMATCH failed baseline")
    out = {source: climb.verdict(n, arm(source, rule)) for source in sources}
    new, old = (arm("supplied", r).get("median_arrival") for r in (rule, "today"))
    out["supplied_no_later"] = new is not None and (old is None or new <= old)
    out["passes"] = all(out[s]["all_met"] for s in sources) and out["supplied_no_later"]
    return out


def compare(new, old):
    """The ratios of two rules' second-half and final errors at the two sizes, and what the
    settings ask of them. Each argument maps a size to the summary of the found arm."""
    def late(arm):
        return float("inf") if arm["median_fine"] is None else arm["median_fine"]

    margin = settings["margin"]
    second, final = ({n: new[n][k]/old[n][k] for n in new} for k in ("second_half", "D"))
    overall = sqrt(second[16]*second[64])
    checks = dict(
        lower=overall <= 1 - margin,
        no_worse=max(*second.values(), *final.values()) <= 1 + margin,
        no_later=all(new[n]["arrivals"] >= old[n]["arrivals"] and new[n]["fine_arrivals"] >= old[n]["fine_arrivals"]
                     and late(new[n]) <= late(old[n]) for n in new))
    return dict(second_half=second, final=final, overall=overall, checks=checks, replaces=all(checks.values()))


def choose(table):
    found_arm = {rule: {n: next(s for s in table if (s["drawers"], s["arm"]) == (n, f"found-{rule}")) for n in (16, 64)}
                 for rule in candidates}
    verdicts = {rule: {n: verdict(n, table, rule) for n in (16, 64)} for rule in candidates}
    eligible = [rule for rule in candidates if all(v["passes"] for v in verdicts[rule].values())]
    winner, steps = (eligible or ["restart"])[0], []
    for rule in eligible[1:]:
        step = compare(found_arm[rule], found_arm[winner])
        steps.append(dict(rule=rule, against=winner, **step))
        if step["replaces"]:
            winner = rule
    # A failed arm has no error to rank.
    scores = {rule: sqrt(s[16]["second_half"]*s[64]["second_half"]) for rule, s in found_arm.items()
              if not s[16]["failed"] and not s[64]["failed"]}
    other = min((r for r in scores if r != "restart"), key=scores.get, default=None)
    third = winner if winner != "restart" else other
    return dict(winner=winner, eligible=eligible, comparisons=steps, second_half=scores,
                rules=["today", "restart", *([third] if third else [])], verdicts=verdicts)


def tables(prefix, runs):
    items, causes, after, rows, table = [], [], [], [], []
    for n in dict.fromkeys(n for n, _ in runs):
        for name in next(r for (m, _), r in runs.items() if m == n):
            group = []
            for seed, r in ((s, r[name]) for (m, s), r in runs.items() if m == n):
                done = r["failed"] is None
                own = found.item_rows(n, seed, name, r) if done else []
                parts = found.cause_rows(n, seed, name, r, own) if done else []
                blocks = after_rows(n, seed, name, r) if done else []
                group.append(seed_row(n, seed, name, r, parts, own, blocks))
                # The items are the same under every rule.
                items += own if name.endswith("-today") else []
                causes += parts
                after += blocks
            rows += group
            table.append(summarise(group))
    rules = list(dict.fromkeys(s["arm"].split("-")[1] for s in table))
    ratios = [row for n in dict.fromkeys(s["drawers"] for s in table) for rule in rules for row in ratio_rows(n, rule, rows)]
    for name, content in (("items", items), ("causes", causes), ("after", after), ("seeds", rows), ("table", table), ("ratios", ratios)):
        climb.write(f"{prefix}{name}.csv", content)
    return table


def main():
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
    climb.commit = git("rev-parse", "HEAD")
    climb.compiler = subprocess.check_output(["ocamlc", "-version"], text=True).strip()
    climb.code = digest([git("ls-tree", "-r", "HEAD", "--", *inputs), climb.compiler])
    rules = list(settings["rules"])
    if not choosing:
        choice = json.loads(selection.read_text())
        climb.recovery["committed"](choice, climb.code, not git("status", "--porcelain", "--", str(selection)))
        rules = choice["rules"]
    runs = {}
    for n, seeds in sizes.items():
        for seed in seeds:
            if args.seeds and seed not in args.seeds:
                continue
            runs[n, seed] = climb.batch(args.phase, n, seed, arms(n, seed, rules), args.resume)
            same(runs[n, seed])
            if choosing:
                anchor(n, seed, runs[n, seed])
    if args.drawers or args.seeds:
        return
    table = tables("choose-" if choosing else "", runs)
    if choosing:
        save(selection, dict(code=climb.code, seeds=settings["choose"], **choose(table)))
    else:
        save(root / "verdict.json", {str(n): {rule: verdict(n, table, rule) for rule in rules} for n in sizes})


if __name__ == "__main__":
    main()
