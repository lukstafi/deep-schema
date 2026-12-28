"""Compare the E4 score tables and selected prose counts with saved records.

Read exactly three contiguous pipe tables in the literal E4 section of
docs/experiments.md. Require the named rows below, percentages to two
places in the first table, integer mistakes/calls in the second and
log losses to five places. The third lists item counts and the signed
all-held difference in the order below. Check the cell count paragraph
ending the first subsection, the first three paragraphs after the
second table, and the admission, mistake and frozen diagnostic counts in
the first three paragraphs after the third table. The diagnostic reads
only the stress-120 test mistakes, all-held delta and test-mean score.
Accept only the literal forms below, allowing
prose line wrapping. Use the named manifest arms, the baseline training
windows at 0–999 and 3,000–3,999, and the saved steps, wrong, log_loss and
outside columns for each growth arm versus current-copy. Compare whole
training blocks before first admission and both splits throughout for
the no-admission reference arm. Ignore other prose, sections, fields
and block scores.
"""

from collections import Counter
import csv
import json
import re
from fractions import Fraction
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


def e4_section(document):
    sections = document.split("\n" + HEADING)
    if len(sections) != 2:
        raise SystemExit("E4 score table: expected one E4 heading   MISMATCH")
    return sections[1].split("\n## ", 1)[0]


def printed_tables(section):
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


def prose_counts(paragraph, pattern, *figures):
    match = re.match(pattern, " ".join(paragraph.split()))
    require(f"E4 {figures[0][0]} prose form", match is not None)
    if match:
        for (name, count), printed in zip(figures, match.groups()):
            require(f"E4 {name}: {count} recorded, {printed} printed",
                    (f"{count:,}" if isinstance(count, int) else count) == printed)


SENSORS = 12
BLOCK = 100
STARTS = (0, 3000)
BASELINES = ("repeat", "current", "current-copy")


def read_blocks():
    blocks = {}
    with (ROOT / "runs/e4/blocks.csv").open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            arm, split = row["arm"], row["split"]
            if arm not in ITEMS.values() and arm not in BASELINES:
                continue
            key = arm, split, int(row["from_step"])
            if key in blocks:
                require(f"E4 {arm} {split} block {key[2]} unique", False)
            blocks[key] = row
    return blocks


def block_mistakes(blocks):
    # The CSV prints each block's wrong rate to nine significant digits.
    # A 100-step block has 1,200 calls, so only one integer can round
    # to a given printed rate.
    scores = {}
    for (arm, split, start), row in blocks.items():
        if arm not in BASELINES or split != "train":
            continue
        if not any(first <= start < first + 1000 for first in STARTS):
            continue
        calls = BLOCK * SENSORS
        scaled = Fraction(row["wrong"]) * calls
        mistakes = round(scaled)
        require(f"E4 {arm} training block {start} mistakes",
                int(row["steps"]) == BLOCK and 0 <= scaled <= calls
                and abs(scaled - mistakes) <= Fraction(calls, 2 * 10**9))
        scores[arm, start] = mistakes
    expected = {(arm, step) for arm in BASELINES for first in STARTS
                for step in range(first, first + 1000, BLOCK)}
    require("E4 training block coverage", scores.keys() == expected)
    return [tuple(sum(scores.get((arm, step), 0)
                      - scores.get(("repeat", step), 0)
                      for step in range(first, first + 1000, BLOCK))
                  for arm in BASELINES[1:]) for first in STARTS]


def check_growth_blocks(arms, blocks):
    def score(row):
        return tuple(Fraction(row[k]) for k in ("steps", "wrong", "log_loss", "outside"))

    for arm in ITEMS.values():
        checks = arms[arm]["growth"]["checks"]
        splits = ("train", "test") if arm == "items" else ("train",)
        for split in splits:
            steps = arms["current-copy"][split]["steps"]
            limit = steps
            if split == "train":
                limit = min((c["step"] for c in checks if c["made"]), default=steps)
            for start in range(0, limit, BLOCK):
                length = min(BLOCK, steps - start)
                if start + length > limit:
                    continue  # This block straddles the admission.
                baseline = blocks.get(("current-copy", split, start))
                row = blocks.get((arm, split, start))
                if (baseline is None or row is None or int(baseline["steps"]) != length
                        or score(row) != score(baseline)):
                    require(f"E4 {arm} {split} block {start} matches current-copy", False)
                    break
            else:
                require(f"E4 {arm} {split} blocks match current-copy", True)


NUMBER = r"([0-9,]+)"


def mistakes(arms, arm, split):
    scores = arms[arm][split]
    return sum(scores[outcome]["mistakes"] for outcome in ("stay", "change"))


def check_prose(section, overall, grouped, arms, blocks):
    def tradeoff(split):
        repeat = arms["repeat"][split]
        copy = arms["current-copy"][split]
        lost = copy["stay"]["mistakes"] - repeat["stay"]["mistakes"]
        gained = repeat["change"]["mistakes"] - copy["change"]["mistakes"]
        return lost, gained

    first = section.split(overall, 1)[1].split("\n### ", 1)[0].strip()
    cells = first.split("\n\n")[-1]
    online, windows, frozen, *_ = (section.split(grouped, 1)[1].strip().split("\n\n")
                                    + ["", "", ""])
    early, late = block_mistakes(blocks)
    online_lost, online_gained = tradeoff("train")
    frozen_lost, frozen_gained = tradeoff("test")
    prose_counts(cells, rf"In {NUMBER} training calls the trace cell made {NUMBER} more mistakes "
                 rf"and the GRU made {NUMBER} more\.$",
                 ("cell training calls", arms["repeat"]["train"]["steps"] * SENSORS),
                 ("trace excess training mistakes", mistakes(arms, "trace", "train") - mistakes(arms, "current", "train")),
                 ("GRU excess training mistakes", mistakes(arms, "gru", "train") - mistakes(arms, "current", "train")))
    prose_counts(online, r"\*\*Learning to repeat accounts for most of the online gap\.\*\* "
                 rf"Starting at repeat cut the excess over fixed repeat from {NUMBER} mistakes to {NUMBER}\. "
                 rf"The heads got {NUMBER} changes right but lost {NUMBER} calls on sensors that stayed put\. ",
                 ("zero-start excess training mistakes", mistakes(arms, "current", "train") - mistakes(arms, "repeat", "train")),
                 ("repeat-start excess training mistakes", mistakes(arms, "current-copy", "train") - mistakes(arms, "repeat", "train")),
                 ("repeat-start training gains on changes", online_gained),
                 ("repeat-start training losses on stays", online_lost))
    prose_counts(windows, r"Most of the cost of learning to copy came early\. In the "
                 r"\[first 1,000 training transitions\]\(\.\./runs/e4/blocks\.csv\), the heads "
                 rf"started at zero made {NUMBER} more mistakes than fixed repeat\. Those "
                 rf"started at repeat made just {NUMBER} more\. By transitions 3,000 to 3,999 "
                 rf"\(counting from zero\), the gaps were much closer at {NUMBER} and {NUMBER}\.$",
                 ("early zero-start excess mistakes", early[0]),
                 ("early repeat-start excess mistakes", early[1]),
                 ("late zero-start excess mistakes", late[0]),
                 ("late repeat-start excess mistakes", late[1]))
    prose_counts(frozen, r"\*\*On frozen test the tradeoff accounts for most of the gap\.\*\* "
                 rf"Even from repeat, the heads lost {NUMBER} stays to gain {NUMBER} changes\. "
                 rf"That leaves {NUMBER} extra mistakes, close to the {NUMBER} from zero\. ",
                 ("repeat-start frozen losses on stays", frozen_lost),
                 ("repeat-start frozen gains on changes", frozen_gained),
                 ("repeat-start excess frozen mistakes", mistakes(arms, "current-copy", "test") - mistakes(arms, "repeat", "test")),
                 ("zero-start excess frozen mistakes", mistakes(arms, "current", "test") - mistakes(arms, "repeat", "test")))


def check_growth_prose(section, growth, arms):
    admissions, comparison, diagnostic, *_ = (
        section.split(growth, 1)[1].strip().split("\n\n") + ["", "", ""]
    )
    stress = arms["stress-120"]
    g = stress["growth"]
    last_check = g["checks"][-1]["step"]
    remaining = stress["train"]["steps"] - last_check
    late = [i for i in g["items"] if i["at"] == last_check and i["extra_mistakes"] > 0]
    require("E4 late useful item updates", all(i["updates"] == remaining for i in late))

    # The paragraph writes its small counts as words.
    def word(n):
        return {2: "two", 4: "four"}.get(n, str(n))

    held = sorted((i["extra_mistakes"] for i in late), reverse=True)
    first_held, second_held, *_ = held + [0, 0]
    prose_counts(admissions,
                 rf"\*\*The run finished with {NUMBER} live items and no refusals\.\*\* "
                 r"([A-Za-z]+) of the ([a-z]+) useful items joined at step " + NUMBER
                 + r"\. Each had just ([a-z]+) updates before training ended\. "
                 r"Holding them individually cost ([a-z]+) and ([a-z]+) extra mistakes on test\.$",
                 ("stress live items", g["kept"]),
                 ("late useful items", word(len(late)).capitalize()),
                 ("stress useful items", word(g["useful"])),
                 ("last admission check", last_check),
                 ("updates left at last check", word(remaining)),
                 ("larger late item holding cost", word(first_held)),
                 ("smaller late item holding cost", word(second_held)))
    require("E4 stress run refusals", g["refused"] == 0)

    def extra(arm, split):
        return mistakes(arms, arm, split) - mistakes(arms, "current-copy", split)

    prose_counts(comparison,
                 rf"Compared with the matched heads, the {NUMBER}-item arm saved {NUMBER} mistakes "
                 rf"online but made {NUMBER} more on test\. Only the limit of {NUMBER} reduced "
                 rf"frozen mistakes, by {NUMBER}\. ",
                 ("stress arm size", g["kept"]),
                 ("stress online mistakes saved", -extra("stress-120", "train")),
                 ("stress extra frozen mistakes", extra("stress-120", "test")),
                 ("improving stress width", arms["stress-16"]["growth"]["cap"]),
                 ("stress 16 frozen mistakes saved", -extra("stress-16", "test")))
    require("E4 only stress 16 reduced frozen mistakes",
            [arm for arm in ITEMS.values() if arm != "items" and extra(arm, "test") < 0]
            == ["stress-16"])

    live = mistakes(arms, "stress-120", "test")
    saved = -g["all_held_extra_mistakes"]
    test_means = stress["all_test_means_mistakes"]
    train_means = live - saved
    variation = live - test_means
    mean_swap = test_means - train_means
    prose_counts(diagnostic,
                 rf"On the same test transitions, the live inputs made {NUMBER} mistakes, "
                 rf"the test means made {NUMBER}, and the training means made {NUMBER}\. "
                 rf"Holding all 100 inputs at their training means \*\*saved {NUMBER} mistakes\*\*\. "
                 rf"Removing frame-to-frame variation at the test means saved {NUMBER} mistakes\. "
                 rf"Swapping in the training means saved {NUMBER} more\. "
                 r"Variation within actions accounts for most of the improvement\.$",
                 ("stress live test mistakes", live),
                 ("stress test-mean mistakes", test_means),
                 ("stress training-mean mistakes", train_means),
                 ("stress total mistakes saved", saved),
                 ("stress mistakes saved by removing variation", variation),
                 ("stress mistakes saved by swapping means", mean_swap))
    require("E4 stress variation accounts for most of the improvement",
            2 * variation > saved > 0)


section = e4_section((ROOT / "docs/experiments.md").read_text(encoding="utf-8"))
manifest = json.loads((ROOT / "runs/e4/manifest.json").read_text(encoding="utf-8"))
arms = {arm["arm"]: arm for arm in manifest["arms"]}
if len(manifest["arms"]) != len(ARMS) or arms.keys() != set(ARMS.values()):
    raise SystemExit("E4 manifest: unexpected or duplicate arms   MISMATCH")

overall, grouped, growth = printed_tables(section)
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
        calls = SENSORS * scores["steps"]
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
    made_at = {c["step"]: c["made"] for c in g["checks"] if c["made"]}
    require(f"E4 {name} admission steps",
            Counter(i["at"] for i in items) == made_at
            and all(0 < step <= arms[key]["train"]["steps"] for step in made_at))
    require(f"E4 {name} usefulness",
            g["useful"] == sum(i["extra_mistakes"] > 0 for i in items))
    require(f"E4 {name} updates",
            g["item_updates"] == sum(i["updates"] for i in items)
            and g["item_updates"] + g["residual_updates"] == 60 * arms[key]["updates"])

require("E4 reference growth arm made no admissions", not arms["items"]["growth"]["items"])
blocks = read_blocks()
check_prose(section, overall, grouped, arms, blocks)
check_growth_blocks(arms, blocks)
check_growth_prose(section, growth, arms)
finish()
