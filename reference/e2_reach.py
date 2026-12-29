"""Summarize when and by how much E2's longer histories found the drawers.

Read only the twelve arm records of runs/e2-reach and print, for each arm
and seed, the first step by which every sticking drawer had received an
item, the last admission of a sticking handle and the range of shares at
which sticking handles were admitted. Then rebuild five statements about
timing and shares and require each, word for word up to line wrapping, in
the subsection of docs/experiments.md that quotes them. Rebuild that
subsection's table of counts and D from runs/e2-reach/table.csv and
require it as printed: any paragraph there with a | must be that table,
line for line. The other sentences are not checked here,
among them those that repeat counts or D.
"""

import csv
import json
from pathlib import Path
import re
from statistics import mean
import sys

from _check import finish, require

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "runs/e2"))
import tables

HEADING = "\n#### Does the creation test look back far enough?\n"
N, GROUP, STEPS = 64, 4, 64 * 65536
SEEDS = 20031, 20032, 20033
FROZEN, BOTH, AGE, SLOW = "residual", "residual-long", "residual-age", "residual-slow"
PARTS = list(tables.layout(N, GROUP))
KIND = {host: kind for kind, hosts in PARTS for host in hosts}


def read(arm, seed):
    path = ROOT / f"runs/e2-reach/{seed}/q2-{arm}-parallel-visits-pair-0.1.json"
    record = json.loads(path.read_text(encoding="utf-8"))
    if (record["command"][1:7] != [str(v) for v in (N, GROUP, seed, STEPS, arm, "parallel")]
            or record["result"]["failed"] is not None):
        raise SystemExit(f"E2 reach: wrong or failed record {path}   MISMATCH")
    return record["result"]["growth"]


def admissions(growth, kind):
    return [(at, share) for at, host, _, share, _ in growth["events"] if KIND[host] == kind]


def covered(growth):
    """First step by which every sticking drawer had received an item, or None."""
    _, _, first, _ = tables.coverage(N, GROUP, growth)
    steps = [at for (kind, _), at in zip(PARTS, first) if kind == "sticking"]
    return None if None in steps else max(steps)


def spread(values):
    return f"{min(values):.3f} to {max(values):.3f}"


runs = {(arm, seed): read(arm, seed) for arm in (FROZEN, BOTH, AGE, SLOW) for seed in SEEDS}
print("  arm            seed   all drawers  last sticking  admission shares")
for (arm, seed), growth in runs.items():
    found = admissions(growth, "sticking")
    last = f"{found[-1][0]:,}" if found else "-"
    whole = covered(growth)
    print(f"  {arm:14} {seed}  {f'{whole:,}' if whole else '-':>11}  {last:>13}  "
          f"{spread([share for _, share in found]) if found else '-'}")

# Handles still under test in both runs of a seed, with a full window in each.
pairs = []
for seed in SEEDS:
    frozen, slow = ({host: share for host, _, share in runs[arm, seed]["remaining"]
                     if KIND[host] == "sticking" and share is not None}
                    for arm in (FROZEN, SLOW))
    pairs += [(frozen[host], slow[host]) for host in frozen.keys() & slow.keys()]
require(f"E2 reach: {sum(b > a for a, b in pairs)} of {len(pairs)} paired shares rose",
        pairs and all(b > a for a, b in pairs))

aged = [event for seed in SEEDS for event in admissions(runs[AGE, seed], "sticking")]
whole = [covered(runs[AGE, seed]) for seed in SEEDS]
if None in whole:
    raise SystemExit("E2 reach: age alone missed a sticking drawer   MISMATCH")
last_item = runs[AGE, SEEDS[0]]["events"][-1][0]
last_convention = [admissions(runs[arm, SEEDS[0]], "convention")[-1][0] for arm in (FROZEN, AGE)]
statements = [
    f"Compare the {len(pairs)} sticking handles still under test in both the frozen and "
    "slow-average runs. The share of error explained by history rose for every one. "
    f"Final shares ranged from {spread([b for _, b in pairs])} against "
    f"{spread([a for a, _ in pairs])} frozen.",
    f"With age alone the test admitted sticking handles at shares of "
    f"{spread([share for _, share in aged])}, from step {min(aged)[0]:,} to {max(aged)[0]:,}.",
    f"It found the last drawer at steps {whole[0]:,}, {whole[1]:,} and {whole[2]:,} in seed order. "
    f"Coverage took most of the {STEPS:,} steps.",
    f"the last item on seed {SEEDS[0]} had only {STEPS - last_item:,} steps left to learn.",
    f"On seed {SEEDS[0]} the last convention handle entered at step {last_convention[0]:,} "
    f"frozen and {last_convention[1]:,} with age alone.",
]
document = (ROOT / "docs/experiments.md").read_text(encoding="utf-8")
sections = document.split(HEADING)
if len(sections) != 2:
    raise SystemExit("E2 reach: expected one subsection heading   MISMATCH")
section = sections[1].split("\n#", 1)[0]
prose = " ".join(section.split())
for statement in statements:
    require(f"E2 reach text: {statement}", statement in prose)

with open(ROOT / "runs/e2-reach/table.csv", encoding="utf-8", newline="") as f:
    rows = list(csv.DictReader(f))
KINDS = "convention", "sticking", "coin"
ARMS = {"Frozen": FROZEN, "Both changes": BOTH, "Age alone": AGE, "Slow average alone": SLOW}
require("E2 reach table: one record for each history, seed and kind",
        sorted((r["arm"], r["seed"], r["kind"]) for r in rows)
        == sorted((arm, str(seed), kind) for arm in ARMS.values() for seed in SEEDS for kind in KINDS))
expected = ["| History | Sticking found | Extra sticking copies | Convention D | Sticking D | Coin D | Overall D |",
            "|---|---:|---:|---:|---:|---:|---:|"]
for name, arm in ARMS.items():
    kinds = {kind: [r for r in rows if (r["arm"], r["kind"]) == (arm, kind)] for kind in KINDS}
    found, total, extra = (sum(int(r[k]) for r in kinds["sticking"]) for k in ("found", "total", "duplicates"))
    errors = [mean(float(r["D_kind"]) for r in kinds[kind]) for kind in KINDS]
    errors.append(mean(float(r["D"]) for r in rows if r["arm"] == arm))
    expected.append(f"| {name} | {found}/{total} | {extra} | " + " | ".join(f"{d:.5f}" for d in errors) + " |")
for line in expected:
    require(f"E2 reach table: {line}", line in section.splitlines())
# A blank line ends a table, and one that is indented or lacks its first | still adds a row.
tables_there = [p.strip("\n") for p in re.split(r"\n[ \t]*(?=\n)", section) if "|" in p]
require("E2 reach table: one table, whole and with no other line", tables_there == ["\n".join(expected)])
finish()
