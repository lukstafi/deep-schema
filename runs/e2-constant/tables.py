"""Write the tables and the verdict of runs/e2-constant from its records, those of runs/e2-search
and the handed items of runs/e2-centre. No learner runs.

Read the fixed records that study.py names and write fixed paths in runs/e2-constant only, under the
rules at the head of study.py. A run that is not there has no row, and the verdict needs them all.

seeds.csv has a row for each run and for each recorded run, `waiting` in the column of forms. Its
columns are those of runs/e2-search/seeds.csv. At 256 the recorded run is cut at the usual length,
so its figures of the end are blank. curves.csv has a row for each check of the finer grid, with
means over the seeds: the errors, and how far the heads could learn by then. A head starts with a
step of 0.1 and after n labels takes 0.1/(1 + n/1,000), and n starts again when items arrive.
`steps` is the sum of these steps from the time a sticking drawer has an item that can be read, for
a handle with the average number of labels, as a mean over those drawers that have one. It is worked
out from the times of the items alone. verdict.json is what the rule says.
"""
import csv
import importlib.util
import json
from math import log
from statistics import mean
import sys

import rule
import study

# The tables of e2-search import a study and a rule by these names.
theirs = importlib.util.spec_from_file_location("rule", "runs/e2-search/rule.py")
sys.modules.update(study=study.search, rule=importlib.util.module_from_spec(theirs))
theirs.loader.exec_module(sys.modules["rule"])
spec = importlib.util.spec_from_file_location("search_tables", "runs/e2-search/tables.py")
search = importlib.util.module_from_spec(spec)
spec.loader.exec_module(search)
sys.modules.update(study=study, rule=rule)
fresh, seeds, settings, block = study.fresh, study.seeds, study.settings, study.centre.block
arms = "handed", "waiting", *study.forms


def result(n, seed, arm):
    if arm == "handed":
        return study.centre.saved(n, seed, "supplied", "centred")
    if arm == "waiting":
        return study.search.saved(n, seed, *study.recorded, study.search.pulls[n])
    return study.saved(n, seed, arm)


def collect():
    """The rows of seeds.csv by size, form and seed."""
    out = {}
    for n in study.pulls:
        for arm in arms[1:]:
            for seed in seeds:
                r = result(n, seed, arm)
                if r is not None:
                    out[n, arm, seed] = search.row(n, seed, study.recorded[0], arm, r, study.pulls[n])
    return out


def steps(n, r, at):
    """The mean over the sticking drawers whose item can be read by then, None without one."""
    owner, kinds, ready = fresh.found.owners(n), [kind for kind, _ in search.centre.layout(n, 4)], {}
    for v in r["items"]:
        cause = owner[v["host"]]
        if v["looked"] is not None and v["looked"] < at and kinds[cause] == "sticking":
            ready[cause] = min(v["looked"], ready.get(cause, at))
    starts = sorted({0, *(e[0] for e in r["growth"]["events"] if e[0] < at)})

    def learned(since, start, end):
        """The sum of the steps between two pulls after a start."""
        return 100*log((1 + (end - start)/(2000*n))/(1 + (since - start)/(2000*n)))

    return mean(sum(learned(max(since, a), a, b) for a, b in zip(starts, [*starts[1:], at]) if b > since) for since in ready.values()) if ready else None


def curves():
    for n in study.pulls:
        for arm in arms:
            runs = [r for r in (result(n, seed, arm) for seed in seeds) if r is not None]
            for at in [b[0] for b in runs[0]["blocks"] if b[0] + block <= study.pulls[n]] if runs else []:
                own = [next(b for b in r["blocks"] if b[0] == at) for r in runs]
                kinds = [search.centre.by_kind(n, b) for b in own]
                learned = [steps(n, r, at) for r in runs]
                yield dict(drawers=n, form=arm, check=at, streams=len(runs), D=mean(b[1] for b in own), **{k: mean(v[k] for v in kinds) for k in kinds[0]},
                           steps=None if None in learned else mean(learned))


def verdict(rows):
    own = {form: {n: [rows[n, form, seed] for seed in seeds] for n in study.pulls} for form in arms[1:]}
    out = {}
    for form in study.forms:
        sizes = {str(n): rule.judge(settings["rule"], n, own[form][n], own["waiting"][n]) for n in study.pulls}
        out[form] = dict(yes=all(v["yes"] for v in sizes.values()), **sizes)
    return dict(forms=out, choice=rule.choose(settings["rule"], own, [form for form, v in out.items() if v["yes"]]))


def write(name, own):
    own = list(own)
    with fresh.e2["output"](study.root / f"{name}.csv") as f:
        out = csv.DictWriter(f, list(own[0]), lineterminator="\n")
        out.writeheader()
        out.writerows(own)
    print(name, len(own), flush=True)


def main():
    rows = collect()
    write("seeds", rows.values())
    write("curves", curves())
    missing = [(n, form, seed) for n in study.pulls for form in study.forms for seed in seeds if (n, form, seed) not in rows]
    if missing:
        print("no verdict without", *missing, flush=True)
        return
    said = verdict(rows)
    fresh.save(study.root / "verdict.json", said)
    print(json.dumps(said, indent=1))


if __name__ == "__main__":
    main()
