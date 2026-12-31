"""Rebuild the three tables of E2's "Can a learner manage with N/2 items?".

Read table.csv, removals.csv and times.csv of runs/e2-copies, which its
tables.py wrote from the records. Work out each table of that section of
docs/experiments.md from them and require the text to hold these three,
line for line, and no other: any paragraph there with a | must be one of
them. The sentences are not checked here, among them those that repeat a
figure of a table. runs/e2-copies/check.py holds the files themselves
against the records.
"""

import csv
from pathlib import Path
from statistics import median

from _check import finish, passage, require, require_tables

ROOT = Path(__file__).resolve().parents[1] / "runs/e2-copies"
NAME, SIZES, SEEDS = "E2 copies", (16, 64), [str(seed) for seed in range(20231, 20241)]
# The items as the text names them, and the limit in items per drawer.
ARMS = {"supplied": ("Handed", 1/2), "found-half": ("Found, copies kept", 1/2),
        "first-half": ("Found, copies removed", 1/2), "found-wide": ("Found, copies kept", 2),
        "first-wide": ("Found, copies removed", 2)}
REMOVING, TIMED = ("first-half", "first-wide"), ("first-half", "found-wide")


def read(name):
    with open(ROOT / f"{name}.csv", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def whole(value):
    """A number of pulls. A half rounds up."""
    return f"{int(float(value) + 0.5):,}"


def tenths(value):
    return f"{float(value):.1f}".removesuffix(".0")


def table(names, texts, rows):
    """The lines of a table whose first columns, so many of them, are no figures."""
    rule = f"|{'---|'*texts}{'---:|'*(len(names) - texts)}"
    names, *rows = (f"| {' | '.join(cells)} |" for cells in (names, *rows))
    return [names, rule, *rows]


means = {(int(r["drawers"]), r["arm"]): r for r in read("table")}
removals, times = read("removals"), read("times")
require(f"{NAME}: one row for each size and arm, over ten streams that all finished",
        sorted(means) == sorted((n, arm) for n in SIZES for arm in ARMS) and len(read("table")) == len(means)
        and all((r["seeds"], r["failed"]) == ("10", "0") for r in means.values()))
require(f"{NAME}: both grids count the same arrivals", all(r["T_arrivals"] == r["fine_arrivals"] for r in means.values()))
require(f"{NAME}: one row of times for each run",
        sorted((r["drawers"], r["arm"], r["seed"]) for r in times)
        == sorted((str(n), arm, seed) for n in SIZES for arm in ARMS for seed in SEEDS))

results, made, late = [], [], []
for n in SIZES:
    for arm, (name, limit) in ARMS.items():
        r, start = means[n, arm], [str(n), name, str(int(limit*n))]
        # The arm that the section is about stands out.
        title = f"**{name}**" if arm == "first-half" else name
        # The text calls a cause covered once an item of it has looked, not when it is admitted.
        results.append([str(n), title, start[2], r["seeds_all_looked"], r["T_arrivals"], whole(r["T_median"]),
                        whole(r["fine_median"]), f"{float(r['D']):.5f}"])
        if arm in REMOVING:
            gone = [v for v in removals if (v["drawers"], v["arm"]) == (str(n), arm)]
            require(f"{NAME}: {len(gone)} rows for the items removed by {arm} at {n}", tenths(len(gone)/len(SEEDS)) == tenths(r["removed"]))
            made.append([str(n), start[2], *(tenths(r[k]) for k in ("made", "copies_made", "removed", "items", "most_alive")),
                         f"{sum(v['copy'] == '0' for v in gone)} of {len(gone)}"])
        if arm in TIMED:
            own = [r for r in times if (r["drawers"], r["arm"]) == (str(n), arm)]
            late.append([*start, *(whole(median(float(r[k]) for r in own)) for k in ("first_look", "item", "looked", "fine"))])

require_tables(NAME, passage(NAME, "### Can a learner manage with N/2 items?"), [
    table(["Drawers", "Items", "Limit", "All causes covered", "Arrived", "Median, doubling grid", "Median, finer grid",
           "Error at the end"], 2, results),
    table(["Drawers", "Limit", "Items made", "Copies made", "Removed", "Left at the end", "Most at once",
           "Removed, but no copy"], 1, made),
    table(["Drawers", "Items", "Limit", "First look of any item", "Last cause's item admitted", "Its look",
           "Arrival, finer grid"], 2, late)])
finish()
