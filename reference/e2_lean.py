"""Rebuild the figures of E2's "Does the smallest learner recover at 64 drawers?".

Read table.csv and pairs.csv of runs/e2-lean, which its tables.py wrote
from the records. Work out the two tables of the result in
docs/experiments.md and require the text there to hold them, line for
line, and no other. RESEARCH.md and runs/README.md print one table each
of the same figures, and must hold it whole.

A cell gives a prediction in brackets after its figure. Predictions, the
sentences and the table before the result, which has no figures, are not
checked. runs/e2-lean/check.py holds the files themselves against the
records.
"""

import csv
from pathlib import Path
import re

from _check import finish, passage, require, require_tables, table_lines, whole

TOP = Path(__file__).resolve().parents[1]
NAME, ARMS = "E2 smallest learner", ("lean-kept", "lean-weeded", "lean-fresh")
HEAD = ["", "Kept", "Weeded", "Fresh start"]
KINDS = {"D": "All", "convention": "Conventions", "sticking_stayed": "Sticking, stayed", "sticking_new": "Sticking, new",
         "coin_stayed": "Coin, stayed", "coin_new": "Coin, new"}
SHORT = {"D": "Error left overall", "convention": "Error on conventions", "sticking_stayed": "Error on sticking drawers, stayed",
         "sticking_new": "Error on sticking drawers, new", "coin_stayed": "Error on coins, stayed", "coin_new": "Error on coins, new"}


def read(name):
    with open(TOP / f"runs/e2-lean/{name}.csv", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def unpredicted(text):
    """The text without its brackets. The address of a link follows its ] without a space, so it stays."""
    return re.sub(r" \([^()]*\)", "", text)


def row(title, figure, show=whole):
    """One figure for each arm, or a blank where the arm has none."""
    return [title, *(show(means[arm][figure]) if means[arm][figure] else "" for arm in ARMS)]


def of_all(count):
    return f"{count} of 30"


def error(value):
    return f"{float(value):.5f}"


rows = read("table")
means = {r["arm"]: r for r in rows}
require(f"{NAME}: one row for each arm at 64 drawers, over thirty streams that all finished",
        len(rows) == len(ARMS) and means.keys() == set(ARMS) and all((r["drawers"], r["seeds"], r["failed"]) == ("64", "30", "0") for r in rows))
beside = {r["arm"]: r for r in read("pairs") if (r["grid"], r["against"]) == ("fine", "lean-fresh")}
require(f"{NAME}: both arms that go on stand beside the fresh start", beside.keys() == set(ARMS[:2]))

arrive, recover = row("Arrive before the change", "before_fine_arrivals", of_all), row("Recover", "fine_arrivals", of_all)
later = "Streams [later](../runs/e2-lean/pairs.csv) than the fresh start"
result = [arrive, recover, row("Time, finer grid, decides", "fine_median"), row("Time, doubling grid", "T_median"),
          *([title, *(beside[arm][k] for arm in ARMS[:2]), ""] for title, k in ((later, "later"), ("Tied with it", "tied"), ("Earlier", "earlier"))),
          row("Items at the end", "items", lambda value: f"{float(value):g}")]
before, *after = passage(NAME, "#### Does the smallest learner recover at 64 drawers?").split("\n**Result.** ")
require(f"{NAME}: one result", len(after) == 1)
require_tables(NAME, unpredicted("".join(after)), [
    table_lines(HEAD, 1, result), table_lines(["Drawers", *HEAD[1:]], 1, [row(title, k, error) for k, title in KINDS.items()])])

short = "\n".join(table_lines(HEAD, 1, [arrive, recover, row("Median pulls to recover", "fine_median"),
                                        *(row(title, k, error) for k, title in SHORT.items())]))
for name in ("RESEARCH.md", "runs/README.md"):
    require(f"{NAME}: the table in {name}", f"\n\n{short}\n\n" in unpredicted((TOP / name).read_text(encoding="utf-8")))
finish()
