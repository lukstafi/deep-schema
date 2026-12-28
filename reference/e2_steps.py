"""Check saved E2 item commands without running the learner.

Read settings.json and arm JSON in the seed folders of full development
and confirmation only. Check every record present, including failed jobs
and stale files with an old step in the name. Check the item clock and
initial step, requiring at least one item command in each phase.
This does not check seed coverage, streams or scores.
Pilot and tuning steps vary by design.
"""

import json
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1] / "runs/e2"
SELECTED = json.loads((ROOT / "settings.json").read_text())["selected"]


def check_step(path, command):
    """Return whether the command uses items. Reject a mismatched step."""
    _, n, group, seed, _, source, _, _, _, clock, step, _ = command
    if path.parent.name != f"{n}-{group}-{seed}" or path.stem.split("-")[1] != source:
        raise ValueError(f"MISMATCH command identity in {path}")
    # Only the two cells, fixed traces and the oracle have no items.
    if source in ("trace", "gru", "traces", "oracle"):
        return False
    # The constant clock ignores the initial step altogether.
    _, item_clock = SELECTED[n]["schedule"]
    if clock != item_clock:
        raise ValueError(f"MISMATCH item clock in {path}: got {clock}, expected {item_clock}")
    expected = SELECTED[n]["item"]
    if float(step) != expected:
        raise ValueError(f"MISMATCH item step in {path}: got {step}, expected {expected}")
    return True


class ItemSteps(unittest.TestCase):
    def test_saved_commands(self):
        for phase in ("development", "confirmation"):
            checked = 0
            for path in (ROOT / phase).glob("*/*.json"):
                if path.name != "stream.json":
                    checked += check_step(path, json.loads(path.read_text())["command"])
            self.assertGreater(checked, 0, f"MISMATCH no records with items in {phase}")

    def test_old_zero_step(self):
        path = Path("16-4-20031/q1-supplied-fixed-visits-pair-0.json")
        command = ["_build/default/bin/e2.exe", "16", "4", "20031", "1048576",
                   "supplied", "fixed", "8", "visits", "pair", "0", "1965683281/310078105120"]
        with self.assertRaisesRegex(ValueError, "MISMATCH item step",
                                    msg="MISMATCH accepted zero step"):
            check_step(path, command)

    def test_constant_clock(self):
        path = Path("16-4-20101/q1-supplied-fixed-visits-constant-0.15.json")
        command = ["_build/default/bin/e2.exe", "16", "4", "20101", "1048576",
                   "supplied", "fixed", "8", "visits", "constant", "0.15", "1965683281/310078105120"]
        with self.assertRaisesRegex(ValueError, "MISMATCH item clock",
                                    msg="MISMATCH accepted constant clock"):
            check_step(path, command)


if __name__ == "__main__":
    unittest.main()
