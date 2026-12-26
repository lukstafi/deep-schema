"""Compare the printed E4 score table with its saved manifest.

Read one contiguous pipe table in the literal E4 section of
docs/experiments.md. Accept its five named arms, two percentages per
arm to two decimal places, and two log losses to five decimal places.
A different table shape fails. Prose, other sections, and manifest
fields outside the arm names and scores are outside this check.
"""

import json
import re
from pathlib import Path

from _check import finish, show

ROOT = Path(__file__).resolve().parents[1]
HEADING = "## E4 · Speech frames\n"
HEADER = "| Arm | Wrong (online) | Wrong (frozen) | Log loss (online) | Log loss (frozen) |"
DIVIDER = "|---|---:|---:|---:|---:|"
ARMS = {
    "Repeat": "repeat",
    "Current sensors": "current",
    "Add sensor pairs": "pairs",
    "Add a trace cell": "trace",
    "Add a GRU": "gru",
}
ROW = re.compile(
    r"\| ([^|]+) \| ([0-9]+\.[0-9]{2})% \| ([0-9]+\.[0-9]{2})% "
    r"\| ([0-9]+\.[0-9]{5}) \| ([0-9]+\.[0-9]{5}) \|"
)


def printed_rows(document):
    sections = document.split("\n" + HEADING)
    if len(sections) != 2:
        raise SystemExit("E4 score table: expected one E4 heading   MISMATCH")
    section = sections[1].split("\n## ", 1)[0]
    tables = re.findall(r"(?m)^(?:\|[^\n]*\n)+", section)
    if len(tables) != 1:
        raise SystemExit("E4 score table: expected one pipe table   MISMATCH")
    lines = tables[0].splitlines()
    if lines[:2] != [HEADER, DIVIDER] or len(lines) != 2 + len(ARMS):
        raise SystemExit("E4 score table: unexpected header or row count   MISMATCH")
    scores = {}
    for row in lines[2:]:
        match = ROW.fullmatch(row)
        if not match:
            raise SystemExit(f"E4 score table: malformed row {row!r}   MISMATCH")
        arm, *values = match.groups()
        if arm not in ARMS or arm in scores:
            raise SystemExit(f"E4 score table: unexpected or duplicate arm {arm!r}   MISMATCH")
        scores[arm] = values
    return scores


document = (ROOT / "docs/experiments.md").read_text(encoding="utf-8")
manifest = json.loads((ROOT / "runs/e4/manifest.json").read_text(encoding="utf-8"))
arms = {arm["arm"]: arm for arm in manifest["arms"]}
if len(manifest["arms"]) != len(ARMS) or arms.keys() != set(ARMS.values()):
    raise SystemExit("E4 manifest: unexpected or duplicate arms   MISMATCH")

for arm, (wrong_train, wrong_test, loss_train, loss_test) in printed_rows(document).items():
    scores = arms[ARMS[arm]]
    for split, wrong, loss in (("train", wrong_train, loss_train),
                               ("test", wrong_test, loss_test)):
        show(f"E4 {arm} {split} wrong (%)", 100 * scores[split]["wrong"], wrong, places=2)
        show(f"E4 {arm} {split} log loss", scores[split]["log_loss"], loss, places=5)

finish()
