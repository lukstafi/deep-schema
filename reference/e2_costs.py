"""Require every run record of E2 to say what the run cost.

docs/experiments.md asks for the time, the steps per second, the peak
memory, and the weights and updates of each arm. Read every JSON file in the folders
of runs/e2 and of each runs/e2-*, and require these figures in it unless
it is one of three kinds that no learner made:

- a stream, whose command generates one,
- a count of which pulls matter, whose command runs e2_grouping.exe,
- a receipt, which names the run that it repeats. That run must have the
  figures itself.

A file of any other kind is taken for a run, so one that lost its figures
is refused. The runs of e2_recovery.exe and of e2.exe --supplied have
their items from the start. They make no creation tests and need no
figures of them, nor of the parts that they do not have.

Not checked: whether a figure is right, and the files directly in a
study's folder, which hold settings and results.
"""

from collections import Counter
import json
from math import isfinite
from pathlib import Path

from _check import finish, require

TOP = Path(__file__).resolve().parents[1]
ABOVE_ZERO = ("processor_seconds", "steps_per_second", "peak_heap_bytes", "head_weights")
COSTS = (*ABOVE_ZERO, "source_weights", "head_updates", "source_updates")
FIGURES = {"run": (*COSTS, "head_auxiliary", "source_auxiliary", "test_weights", "test_fits"),
           "recovery run": (*COSTS, "source_auxiliary"), "supplied run": COSTS}


def kind(record):
    """What made a record, and for a receipt the run that it names."""
    result = record.get("result", record)
    program, *words = record.get("command") or result["command"]
    if words[0] in ("--generate", "--generate-change"):
        return "stream", None
    if program.endswith("/e2_grouping.exe"):
        return "count", None
    if "repeats" in result:
        return "receipt", result["repeats"]
    return "recovery run" if program.endswith("/e2_recovery.exe") else "supplied run" if words[0] == "--supplied" else "run", None


def lacking(what, record):
    """The figures that a run does not have."""
    result = record.get("result", record)
    fine = lambda k: type(result.get(k)) in (int, float) and isfinite(result[k]) and (result[k] > 0 or k not in ABOVE_ZERO and result[k] == 0)
    return [k for k in FIGURES[what] if not fine(k)]


whole, receipts, wrong, example = set(), [], [], {}
for study in sorted((TOP / "runs").glob("e2*")):
    kinds = Counter()
    for path in sorted(study.glob("*/**/*.json")):
        name = str(path.relative_to(TOP))
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
            what, repeated = kind(record)
        except (ValueError, KeyError, IndexError, TypeError, AttributeError) as error:
            wrong.append(f"{name} is no record: {error!r}")
            continue
        kinds[what] += 1
        if what == "receipt":
            receipts.append((name, repeated))
        elif what in FIGURES:
            missing = lacking(what, record)
            if missing:
                wrong.append(f"{name} lacks {', '.join(missing)}")
            else:
                whole.add(name)
                example.setdefault(what, record)
    print(f"  {study.name}: {', '.join(f'{what} {count}' for what, count in sorted(kinds.items()))}")
wrong += [f"{name} repeats {repeated}, which is no run with its figures" for name, repeated in receipts if repeated not in whole]
for line in wrong:
    require(line, False)
require(f"E2 costs: {len(whole)} runs have their figures and {len(receipts)} receipts name one of them", whole and not wrong)

# A run that lost a figure, or has one that is no number, is refused for that figure.
for what, record in example.items():
    spoilt = [(k, dict(record, result=dict(record["result"], **{k: value})))
              for k in FIGURES[what] for value in (None, float("nan"), -1)]
    require(f"E2 costs: a {what} without one of its figures is refused, whichever it is",
            all((kind(own)[0], lacking(what, own)) == (what, [k]) for k, own in spoilt))
finish()
