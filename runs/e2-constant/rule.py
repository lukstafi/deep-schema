"""The rule of settings.json, on the rows of seeds.csv. Reads and writes nothing."""
import runpy

middle, ratio = (runpy.run_path("runs/e2-search/rule.py")[k] for k in ("middle", "ratio"))


def judge(rule, n, new, old):
    """A form's rows beside the recorded ones, in the same order of seeds."""
    if [r["seed"] for r in new] != [r["seed"] for r in old] or not new:
        raise ValueError("MISMATCH seeds of two arms")
    out = {k: sum(r[k] for r in new) for k in rule["none"]}
    tests = {k: v == 0 for k, v in out.items()}
    out["copies_made"] = [sum(r["copies_made"] for r in rows) for rows in (new, old)]
    tests["copies_made"] = out["copies_made"][0] <= out["copies_made"][1]
    for grid in ("T", "fine"):
        there = [sum(r[grid] is not None for r in rows) for rows in (new, old)]
        mine, theirs = medians = [middle([r[grid] for r in rows]) for rows in (new, old)]
        out[grid] = dict(arrive=there, median=medians)
        tests[grid] = there[0] >= there[1] and (theirs is None or mine is not None and mine <= theirs)
        if rule["sooner"].get(str(n)) == grid:
            tests["sooner"] = mine is not None and (theirs is None or mine < theirs)
    for figure in rule["figures"][str(n)]:
        out[figure] = ratio(new, old, figure)
        tests[figure] = out[figure] <= rule["error"]
    return dict(yes=all(tests.values()), fails=[k for k, held in tests.items() if not held], **out)


def choose(rule, rows, passed):
    """The form that the learner takes, None if it stays as it is. rows are those of each form by size."""
    if len(passed) < 2:
        return passed[0] if passed else None
    lean, full = "own-constant", "constant"
    later = middle([r["fine"] for r in rows[lean][256]]) > middle([r["fine"] for r in rows[full][256]])
    worse = any(ratio(rows[lean][int(n)], rows[full][int(n)], k) > rule["error"] for n, own in rule["figures"].items() for k in own)
    return full if later or worse else lean
