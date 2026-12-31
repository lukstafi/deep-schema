"""The rule of settings.json, on the rows of seeds.csv. Reads and writes nothing.

A row is a dictionary with the seed, `finest`, `fine` and `T`, the errors `D` and `second_half`, and
for a learner that goes on `before_finest`. A miss is None.
"""
from math import inf, prod
from statistics import median


def time(t):
    return inf if t is None else t


def middle(times):
    out = median(map(time, times))
    return None if out == inf else out


def paired(new, old):
    if [r["seed"] for r in new] != [r["seed"] for r in old] or len({r["seed"] for r in new}) != 3:
        raise ValueError("MISMATCH the three streams of two arms")
    return list(zip(new, old))


def ratios(new, old):
    return {k: prod(a[k]/b[k] for a, b in paired(new, old))**(1/3) for k in ("D", "second_half")}


def counts(new, old):
    """On how many streams the new arm is later, tied and earlier."""
    both = [(time(a["finest"]), time(b["finest"])) for a, b in paired(new, old)]
    return [sum(a > b for a, b in both), sum(a == b for a, b in both), sum(a < b for a, b in both)]


def medians(new, old):
    return {g: [middle(r[g] for r in own) for own in (new, old)] for g in ("finest", "fine", "T")}


def early(new, old):
    later, tied, earlier = counts(new, old)
    ready = all(r["before_finest"] is not None for r in new)
    recovers = sum(r["finest"] is not None for r in new)
    says = "no" if later >= 2 else "yes" if ready and recovers == 3 and later == 0 else "cannot tell"
    return dict(says=says, recovers=recovers, later=later, tied=tied, earlier=earlier, medians=medians(new, old), ratios=ratios(new, old))


def fresh(new, start, most):
    later, tied, earlier = counts(new, start)
    one, two = (middle(r["finest"] for r in own) for own in (new, start))
    return dict(not_late=one is not None and one <= time(two)*most, later=later, tied=tied, earlier=earlier,
                medians=medians(new, start), ratios=ratios(new, start))


def keeps(new, old, most):
    """The gain of the faster search, where the world does not change."""
    pairs = paired(new, old)
    out = {k: sum(r[k] for r in new) for k in ("missed", "not_ready", "coin_items", "wrongly_removed")}
    tests = {k: v == 0 for k, v in out.items()}
    out["copies_made"] = [sum(r["copies_made"] for r in own) for own in (new, old)]
    tests["copies_made"] = out["copies_made"][0] <= out["copies_made"][1]
    out["ready"] = [[a["ready"], b["ready"]] for a, b in pairs]
    tests["ready"] = all(time(a) <= time(b) for a, b in out["ready"])
    out["arrive"], out["medians"] = {}, medians(new, old)
    for g, (one, two) in out["medians"].items():
        there = out["arrive"][g] = [sum(r[g] is not None for r in own) for own in (new, old)]
        tests[g] = there[0] >= there[1] and time(one) <= time(two)
    out["ratios"] = ratios(new, old)
    tests.update({k: v <= most for k, v in out["ratios"].items()})
    return dict(yes=all(tests.values()), fails=[k for k, held in tests.items() if not held], **out)
