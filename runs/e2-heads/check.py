"""Check the records in runs/e2-heads without the study's code. Rebuild every look from the
streams with runs/e2-found/check.py. From the saved blocks and errors compute again each
arrival, the starts of the blocks after a change, the verdicts and the choice, straight
from settings.json, and compare them with what was saved. No learner runs.

Reads the fixed records of one phase and writes nothing. The only argument is the phase.
Runs only the generator built in this checkout.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction
import json
from pathlib import Path
import runpy
from statistics import mean, median

root = Path("runs/e2-heads")
rebuild = runpy.run_path("runs/e2-found/check.py")["check"]
order = ("restart", "look", "touched", "weights")
never = float("inf")


def looks(folder):
    return rebuild(folder)


def pins(text):
    rows = dict(map(str.strip, line.split("=", 1)) for line in text.splitlines() if "=" in line)
    return {n: Fraction(rows[f"workshop.threshold.{n}.pinned"]) for n in (16, 64)}


def arrives(blocks, pin):
    """The step after the last miss, None if the last block misses."""
    misses = [i for i, b in enumerate(blocks) if not b[1] < pin]
    rest = blocks[misses[-1]+1:] if misses else blocks
    return rest[0][0] if rest else None


def doubling(blocks):
    return [b for b in blocks if b[0] % 1000 == 0 and bin(b[0]//1000).count("1") == 1]


def read(name, n, r, pin):
    """Final error, second-half error and both arrivals, after checking the saved ones."""
    if r["failed"] is not None:
        return None
    times = arrives(doubling(r["blocks"]), pin), arrives(r["blocks"], pin)
    if times != (r["T"], r["fine"]):
        raise ValueError(f"MISMATCH arrival of {name}")
    changes = {e[0] for e in r["growth"]["events"]} | {v["looked"] for v in r["items"]}
    if [b[0] for b in r["after"]] != sorted(c for c in changes if c and c + 10000 <= 65536*n):
        raise ValueError(f"MISMATCH blocks after changes of {name}")
    return r["final"][1], r["selection"], *(never if t is None else t for t in times)


def meets(runs, pin):
    if None in runs:
        return dict(conditions=False, all_met=False)
    more = lambda flags: 2*sum(flags) > len(runs)
    met = dict(mean=mean(r[0] for r in runs) < pin, seeds=more([r[0] < pin for r in runs]),
               arrivals=more([r[2] < never for r in runs]))
    return dict(conditions=met, all_met=all(met.values()))


def middle(runs, k):
    times = [r[k] for r in runs if r is not None and r[k] < never] if None not in runs else []
    return median(times) if times else never


def judge(data, n, rule, pin):
    out = {s: meets(data[n, s, rule], pin) for s in ("found", "supplied")}
    new, old = (middle(data[n, "supplied", r], 2) for r in (rule, "today"))
    out["supplied_no_later"] = new < never and new <= old
    out["passes"] = out["found"]["all_met"] and out["supplied"]["all_met"] and out["supplied_no_later"]
    return out


def winner(data, verdicts, margin):
    able = [r for r in order if all(verdicts[n][r]["passes"] for n in (16, 64))]
    best = able[0] if able else "restart"
    for rule in able[1:]:
        product, good = 1, True
        for n in (16, 64):
            new, old = data[n, "found", rule], data[n, "found", best]
            final, second = (mean(r[k] for r in new) / mean(r[k] for r in old) for k in (0, 1))
            product *= second
            arrived = [[sum(r[k] < never for r in runs) for k in (2, 3)] for runs in (new, old)]
            good &= (max(final, second) <= 1 + margin and middle(new, 3) <= middle(old, 3)
                     and all(a >= b for a, b in zip(*arrived)))
        if good and product**0.5 <= 1 - margin:
            best = rule
    return best


def reported(data, best):
    """The rules a report shows: today's, the restart and the winner or its nearest rival."""
    if best != "restart":
        return ["today", "restart", best]
    ran = [r for r in order[1:] if all(None not in data[n, "found", r] for n in (16, 64))]
    second = {r: mean(x[1] for x in data[16, "found", r]) * mean(x[1] for x in data[64, "found", r]) for r in ran}
    return ["today", "restart", *sorted(ran, key=second.get)[:1]]


def main(phase):
    settings = json.loads((root / "settings.json").read_text())
    pin = pins(Path("reference/expected.txt").read_text())
    seeds = {n: settings["choose"] if phase == "choose" else settings["report"][str(n)] for n in (16, 64)}
    choice = json.loads((root / "selection.json").read_text())
    rules = ["today", *order] if phase == "choose" else choice["rules"]
    folders = [root / phase / f"{n}-{seed}" for n in seeds for seed in seeds[n]]
    data = {(n, s, rule): [read(f"{n}-{seed} {s}-{rule}", n, json.loads(
                (root / phase / f"{n}-{seed}" / f"{s}-{rule}.json").read_text())["result"], pin[n]) for seed in seeds[n]]
            for n in seeds for s in ("found", "supplied") for rule in rules}
    verdicts = {n: {rule: judge(data, n, rule, pin[n]) for rule in rules} for n in seeds}
    if phase == "choose":
        saved = {n: {r: choice["verdicts"][r][str(n)] for r in order} for n in seeds}
        if any(verdicts[n][r] != saved[n][r] for n in seeds for r in order):
            raise ValueError("MISMATCH verdicts of the choice")
        best = winner(data, verdicts, settings["margin"])
        if (best, reported(data, best)) != (choice["winner"], choice["rules"]):
            raise ValueError("MISMATCH choice")
    elif json.loads((root / "verdict.json").read_text()) != {str(n): v for n, v in verdicts.items()}:
        raise ValueError("MISMATCH verdict")
    print("arrivals, blocks and verdicts agree", flush=True)
    with ProcessPoolExecutor(max_workers=2) as pool:
        for name, count in pool.map(looks, folders):
            if not count:
                raise ValueError(f"MISMATCH {name} has no items")
            print(name, count, "items agree", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=["choose", "report"], default="report")
    main(parser.parse_args().phase)
