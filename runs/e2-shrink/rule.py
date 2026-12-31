"""The rules of settings.json, on figures that are given. Reads and writes nothing but the rule that
it borrows from runs/e2-constant."""
import runpy

borrowed = runpy.run_path("runs/e2-constant/rule.py")
judge, middle, ratio = (borrowed[k] for k in ("judge", "middle", "ratio"))


def cause(rule, new, old):
    """What the step alone does. Each side has a row for each seed with its error at the check."""
    if [r["seed"] for r in new] != [r["seed"] for r in old] or not new:
        raise ValueError("MISMATCH seeds of two arms")
    figure = ratio(new, old, "check_D")
    says = "holds" if figure <= rule["holds"] else "half" if figure <= rule["half"] else "wrong or small"
    return dict(figure=figure, says=says, ratios=[a["check_D"]/b["check_D"] for a, b in zip(new, old)])


def number(rule, kind, rows):
    """The number of a rule for the step from the trial's rows, by arm and size."""
    out = {}
    for arm in (a for a in rule["arms"] if a.split("-")[0] == kind):
        fails = []
        for n in (16, 64):
            new, old = rows[arm][n], rows["none"][n]
            for grid in ("T", "fine"):
                there = [sum(r[grid] is not None for r in own) for own in (new, old)]
                mine, theirs = (middle([r[grid] for r in own]) for own in (new, old))
                if there[0] < there[1] or theirs is not None and (mine is None or mine > theirs):
                    fails.append(f"{n} {grid}")
            fails += [f"{n} {k}" for k in ("D", "second_half") if ratio(new, old, k) > rule["error"]]
        out[int(arm.split("-")[1])] = dict(fails=fails, error=ratio(rows[arm][256], rows["none"][256], "check_D"))
    fit = [c for c, v in out.items() if not v["fails"]]
    return dict(number=min(fit, key=lambda c: out[c]["error"]) if fit else rule["otherwise"][kind], arms={str(c): v for c, v in out.items()})


def winner(rows, passed):
    """The rule that the learner takes, None if none passes. rows are those of each rule at 256."""
    late = float("inf")

    def order(kind):
        time = middle([r["fine"] for r in rows[kind]])
        return late if time is None else time, ratio(rows[kind], rows["hold"], "check_D"), kind != "hold"
    return min(passed, key=order) if passed else None
