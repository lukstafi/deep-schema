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
from math import isclose, prod, sqrt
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
    lines = (line.split("#")[0] for line in text.splitlines())
    rows = dict(map(str.strip, line.split("=", 1)) for line in lines if "=" in line)
    return {n: Fraction(rows[f"workshop.threshold.{n}.pinned"]) for n in (16, 64, 256)}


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


def quiet(name, rule, r, today):
    """Before a rule can first act, its arm scores every block as today's step does, those
    after a change and the final one included. If it never acts, the second half agrees too."""
    if rule == "restart":
        acts = [e[0] for e in r["growth"]["events"] if e[0]]
    else:
        acts = [v["looked"] for v in r["items"] if v["looked"] is not None]
    first = min(acts, default=never)

    def early(x):
        blocks = [b for b in [*x["blocks"], *x["after"], x["final"]] if b[0] + 10000 <= first]
        return blocks, x["selection"] if first == never else None

    if early(r) != early(today):
        raise ValueError(f"MISMATCH early change of {name}")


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


def second_half(data, rule):
    """The geometric mean of the two sizes, None if a run failed."""
    runs = [data[n, "found", rule] for n in (16, 64)]
    return None if any(None in r for r in runs) else sqrt(prod(mean(x[1] for x in r) for r in runs))


def winner(data, verdicts, margin):
    """The rule that stays, and every comparison on the way."""
    able = [r for r in order if all(verdicts[n][r]["passes"] for n in (16, 64))]
    best, steps = able[0] if able else "restart", []
    for rule in able[1:]:
        final, second, arrived = {}, {}, True
        for n in (16, 64):
            new, old = data[n, "found", rule], data[n, "found", best]
            final[n], second[n] = (mean(r[k] for r in new) / mean(r[k] for r in old) for k in (0, 1))
            counts = [[sum(r[k] < never for r in runs) for k in (2, 3)] for runs in (new, old)]
            arrived &= middle(new, 3) <= middle(old, 3) and all(a >= b for a, b in zip(*counts))
        overall = sqrt(second[16]*second[64])
        checks = dict(lower=overall <= 1 - margin, no_later=arrived,
                      no_worse=max(*final.values(), *second.values()) <= 1 + margin)
        steps.append(dict(rule=rule, against=best, second_half=second, final=final, overall=overall, checks=checks,
                          replaces=all(checks.values())))
        if steps[-1]["replaces"]:
            best = rule
    return best, steps


def agrees(value, saved):
    """The same structure, with numbers apart by no more than rounding. JSON names keys by text."""
    if isinstance(value, dict):
        return (isinstance(saved, dict) and {str(k) for k in value} == saved.keys()
                and all(agrees(v, saved[str(k)]) for k, v in value.items()))
    if isinstance(value, list):
        return isinstance(saved, list) and len(value) == len(saved) and all(map(agrees, value, saved))
    if type(value) is float and type(saved) is float:
        return isclose(value, saved, rel_tol=1e-12)
    return type(value) is type(saved) and value == saved


def reported(data, best):
    """The rules a report shows: today's, the restart and the winner or its nearest rival."""
    if best != "restart":
        return ["today", "restart", best]
    second = {r: second_half(data, r) for r in order[1:]}
    ran = [r for r in second if second[r] is not None]
    return ["today", "restart", *sorted(ran, key=second.get)[:1]]


def main(phase):
    settings = json.loads((root / "settings.json").read_text())
    pin = pins(Path("reference/expected.txt").read_text())
    seeds = {n: settings["choose"] if phase == "choose" else settings["report"][str(n)] for n in (16, 64)}
    choice = json.loads((root / "selection.json").read_text())
    rules = ["today", *order] if phase == "choose" else choice["rules"]
    folders = [root / phase / f"{n}-{seed}" for n in seeds for seed in seeds[n]]
    data = {}
    for n in seeds:
        for s in ("found", "supplied"):
            raw = {rule: [json.loads((root / phase / f"{n}-{seed}" / f"{s}-{rule}.json").read_text())["result"]
                          for seed in seeds[n]] for rule in rules}
            for rule, runs in raw.items():
                names = [f"{n}-{seed} {s}-{rule}" for seed in seeds[n]]
                data[n, s, rule] = [read(name, n, r, pin[n]) for name, r in zip(names, runs)]
                for name, r, today in zip(names, runs, raw["today"]):
                    if rule != "today" and r["failed"] is None and today["failed"] is None:
                        quiet(name, rule, r, today)
    # Without every run of today's step there is no arrival to compare with.
    if any(None in data[n, "supplied", "today"] for n in seeds):
        raise ValueError("MISMATCH failed baseline")
    verdicts = {n: {rule: judge(data, n, rule, pin[n]) for rule in rules} for n in seeds}
    if phase == "choose":
        saved = {n: {r: choice["verdicts"][r][str(n)] for r in order} for n in seeds}
        if any(verdicts[n][r] != saved[n][r] for n in seeds for r in order):
            raise ValueError("MISMATCH verdicts of the choice")
        best, steps = winner(data, verdicts, settings["margin"])
        scores = {r: second_half(data, r) for r in order}
        again = dict(winner=best, rules=reported(data, best), comparisons=steps,
                     second_half={r: v for r, v in scores.items() if v is not None})
        if not agrees(again, {k: choice[k] for k in again}):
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
