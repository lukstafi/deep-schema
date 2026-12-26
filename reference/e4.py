"""Compare the printed E4 score tables with their saved manifest.

Read exactly three contiguous pipe tables in the literal E4 section of
docs/experiments.md. Require the named rows below, percentages to two
places in the first table, integer mistakes/calls in the second and
log losses to five places. The third lists item counts and the signed
all-held difference in the order below. Ignore prose, other sections
and manifest fields outside the arm names, step counts, scores and
growth accounting.
"""

import json
import re
from pathlib import Path

from _check import finish, require, show

ROOT = Path(__file__).resolve().parents[1]
HEADING = "## E4 · Speech frames\n"
HEADER = "| Arm | Wrong (online) | Wrong (frozen) | Log loss (online) | Log loss (frozen) |"
GROUP_HEADER = HEADER.replace("Arm", "Start and outcome")
DIVIDER = "|---|---:|---:|---:|---:|"
ITEMS = {
    "Items from repeat": "items",
    **{f"Stress {cap}": f"stress-{cap}" for cap in (1, 4, 16, 64, 120)},
}
ARMS = {
    "Repeat": "repeat",
    "Current sensors": "current",
    "Add sensor pairs": "pairs",
    "Add a trace cell": "trace",
    "Add a GRU": "gru",
    "Current sensors from repeat": "current-copy",
    **ITEMS,
}
GROUPS = {
    f"{start}, {outcome}": (arm, outcome)
    for start, arm in (("Fixed repeat", "repeat"), ("Zero", "current"),
                       ("Repeat", "current-copy"))
    for outcome in ("stay", "change")
}
PERCENT = r"([0-9]+\.[0-9]{2})%"
COUNTS = r"([0-9]+/[0-9]+)"
LOSS = r"([0-9]+\.[0-9]{5})"


def printed_tables(document):
    sections = document.split("\n" + HEADING)
    if len(sections) != 2:
        raise SystemExit("E4 score table: expected one E4 heading   MISMATCH")
    section = sections[1].split("\n## ", 1)[0]
    tables = re.findall(r"(?m)^(?:\|[^\n]*\n)+", section)
    if len(tables) != 3:
        raise SystemExit("E4 score tables: expected three pipe tables   MISMATCH")
    return tables


def printed_rows(table, header, names, wrong):
    lines = table.splitlines()
    if lines[:2] != [header, DIVIDER] or len(lines) != 2 + len(names):
        raise SystemExit("E4 score table: unexpected header or row count   MISMATCH")
    pattern = re.compile(rf"\| ([^|]+) \| {wrong} \| {wrong} \| {LOSS} \| {LOSS} \|")
    scores = {}
    for row in lines[2:]:
        match = pattern.fullmatch(row)
        if not match:
            raise SystemExit(f"E4 score table: malformed row {row!r}   MISMATCH")
        arm, *values = match.groups()
        if arm not in names or arm in scores:
            raise SystemExit(f"E4 score table: unexpected or duplicate arm {arm!r}   MISMATCH")
        scores[arm] = values
    return scores


document = (ROOT / "docs/experiments.md").read_text(encoding="utf-8")
manifest = json.loads((ROOT / "runs/e4/manifest.json").read_text(encoding="utf-8"))
arms = {arm["arm"]: arm for arm in manifest["arms"]}
if len(manifest["arms"]) != len(ARMS) or arms.keys() != set(ARMS.values()):
    raise SystemExit("E4 manifest: unexpected or duplicate arms   MISMATCH")

overall, grouped, growth = printed_tables(document)
for arm, (wrong_train, wrong_test, loss_train, loss_test) in printed_rows(
        overall, HEADER, ARMS, PERCENT).items():
    scores = arms[ARMS[arm]]
    for split, wrong, loss in (("train", wrong_train, loss_train),
                               ("test", wrong_test, loss_test)):
        show(f"E4 {arm} {split} wrong (%)", 100 * scores[split]["wrong"], wrong, places=2)
        show(f"E4 {arm} {split} log loss", scores[split]["log_loss"], loss, places=5)

for name, (wrong_train, wrong_test, loss_train, loss_test) in printed_rows(
        grouped, GROUP_HEADER, GROUPS, COUNTS).items():
    arm, outcome = GROUPS[name]
    for split, wrong, loss in (("train", wrong_train, loss_train),
                               ("test", wrong_test, loss_test)):
        group = arms[arm][split][outcome]
        require(f"E4 {name} {split} mistakes/calls",
                wrong == f"{group['mistakes']}/{group['calls']}")
        show(f"E4 {name} {split} log loss", group["log_loss"], loss, places=5)

# A frame contributes twelve calls, which need not all be in the same group.
for arm, result in arms.items():
    for split in ("train", "test"):
        scores = result[split]
        outcomes = ("stay", "change")
        groups = [scores[k] for k in outcomes]
        # The observed bins alone determine which calls changed.
        require(f"E4 {arm} {split} shared groups",
                all(scores[k]["calls"] == arms["repeat"][split][k]["calls"]
                    for k in outcomes))
        calls = 12 * scores["steps"]
        require(f"E4 {arm} {split} calls", sum(g["calls"] for g in groups) == calls)
        show(f"E4 {arm} {split} pooled wrong", sum(g["mistakes"] for g in groups) / calls,
             scores["wrong"], tol=1e-12, ref="overall")
        show(f"E4 {arm} {split} pooled loss",
             sum(g["calls"] * g["log_loss"] for g in groups) / calls,
             scores["log_loss"], tol=1e-10, ref="overall")

lines = growth.splitlines()
require("E4 growth header", len(lines) == 2 + len(ITEMS) and lines[:2] == [
    "| Arm | Requests | Refused | Made | Kept | Useful | All held |",
    "|---|---:|---:|---:|---:|---:|---:|",
])
for row, (name, key) in enumerate(ITEMS.items(), start=2):
    g = arms[key]["growth"]
    items = g["items"]
    fields = ("requested", "refused", "made", "kept", "useful", "all_held_extra_mistakes")
    counts = " | ".join(str(g[k]) for k in fields)
    require(f"E4 {name} counts",
            row < len(lines) and lines[row] == f"| {name} | {counts} |")
    require(f"E4 {name} admissions",
            g["requested"] == sum(c["requested"] for c in g["checks"])
            and g["requested"] == g["made"] + g["refused"]
            and g["made"] == sum(c["made"] for c in g["checks"])
            == g["kept"] == len(items) <= g["cap"])
    require(f"E4 {name} usefulness",
            g["useful"] == sum(i["extra_mistakes"] > 0 for i in items))
    require(f"E4 {name} updates",
            g["item_updates"] == sum(i["updates"] for i in items)
            and g["item_updates"] + g["residual_updates"] == 60 * arms[key]["updates"])

finish()
