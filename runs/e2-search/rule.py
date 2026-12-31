"""The rule of settings.json, on the rows of seeds.csv. Reads and writes nothing."""
from math import inf, prod
from statistics import median


def middle(times):
    """The median, None if it is a miss."""
    own = median(inf if t is None else t for t in times)
    return None if own == inf else own


def ratio(new, old, figure):
    """The geometric mean of the ratios, None where a row lacks the figure."""
    pairs = [(a[figure], b[figure]) for a, b in zip(new, old, strict=True)]
    return None if any(None in pair for pair in pairs) else prod(a/b for a, b in pairs)**(1/len(pairs))


def judge(rule, n, new, old):
    """A form's rows beside the recorded ones, in the same order of seeds."""
    if [r["seed"] for r in new] != [r["seed"] for r in old] or not new:
        raise ValueError("MISMATCH seeds of two arms")
    out = {k: sum(r[k] for r in new) for k in rule["none"]}
    tests = {k: v == 0 for k, v in out.items()}
    out["copies_made"] = [sum(r["copies_made"] for r in rows) for rows in (new, old)]
    tests["copies_made"] = out["copies_made"][0] <= out["copies_made"][1]
    ready, most = ratio(new, old, "all_ready_at"), rule["ready"][str(n)]
    out["ready"] = ready
    tests["ready"] = ready is not None and (ready < most if n == 256 else ready <= most)
    for grid in ("T", "fine"):
        there = [sum(r[grid] is not None for r in rows) for rows in (new, old)]
        medians = [middle([r[grid] for r in rows]) for rows in (new, old)]
        out[grid] = dict(arrive=there, median=medians)
        tests[grid] = there[0] >= there[1] and (medians[1] is None or medians[0] is not None and medians[0] <= medians[1])
    for figure in ("check_D",) if n == 256 else ("D", "second_half"):
        out[figure] = ratio(new, old, figure)
        tests[figure] = out[figure] <= rule["error"]
    return dict(yes=all(tests.values()), fails=[k for k, held in tests.items() if not held], **out)
