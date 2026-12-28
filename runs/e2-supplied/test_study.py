"""Hand checks and frozen replay inventory, no learners or files written."""
import csv
import io
import json
import unittest
from contextlib import nullcontext
from unittest.mock import MagicMock, patch

import tables

import study as s


class Study(unittest.TestCase):
    def test_seeds(self):
        s.check_seeds(s.choose, s.report)
        for bad in (20031, 20101, 20130):
            with self.assertRaisesRegex(ValueError, "MISMATCH seed"):
                s.check_seeds(s.choose, [bad])

    def test_prefix_selection(self):
        def run(arm, step):
            return dict(blocks=[dict(steps=16*65536*m, selection=abs(step-0.06))
                                for m in s.horizons[arm] if m < 16 or step != 0.06])

        jobs = {(a, t): run(a, t) for a in s.horizons for t in s.grid}
        choices = s.select(16, [jobs]*3)
        self.assertEqual(choices["pair", 4]["step"], 0.06)
        self.assertFalse(choices["pair", 16]["bracketed"])

    def test_commands(self):
        jobs = list(s.replay_jobs(False, "5.5.1"))
        self.assertEqual(len(jobs), 60)
        self.assertEqual(len(list(s.replay_jobs(True, "5.5.1"))), 56)
        _, cmd, r = jobs[0]
        with self.assertRaisesRegex(ValueError, "MISMATCH replay command", msg="MISMATCH command"):
            s.check_command(dict(r, command=["other", *cmd[1:]]), cmd, "5.5.1")
        with self.assertRaisesRegex(ValueError, "MISMATCH replay needs", msg="MISMATCH compiler"):
            s.check_command(r, cmd, "other")

    def test_replay(self):
        result = dict(host_id="x", D=0.02)
        record = dict(result=result, checksum=s.e2["checksum"](result))
        s.check_replay(record, dict(D=0.02, processor_seconds=1))
        with self.assertRaisesRegex(ValueError, "MISMATCH replay"):
            s.check_replay(record, dict(D=0.03))

    def test_columns(self):
        idle = dict(pairs=12, used=36, offered=36, learned=3, maps=3, variance=0.125)
        touch = dict(pairs=4, used=0, offered=12, learned=0, maps=4, variance=None)
        kind = dict(head=0.25, item=0.5, idle=idle, touch=touch)
        gaps = [[10, 0.9], [100, 0.1], [200, 0.2], [300, 0.3], [39390, 0.4]]
        b = dict(steps=1048576, samples=5243, convention=kind, sticking=kind,
                 coin=0.25, D=0.25, gaps=gaps)
        later = dict(kind, idle=dict(idle, used=144, offered=144))
        r = dict(source_updates=288, head_updates=4194304, head_weights=32,
                 source_weights=12, fixed_weights=16, failed=None,
                 blocks=[b, dict(b, steps=4194304, sticking=later, convention=later)])
        root = MagicMock()
        root.__truediv__.return_value = root
        root.read_text.return_value = json.dumps(dict(result=r, checksum=s.e2["checksum"](r)))
        stream = io.StringIO()
        with patch.multiple(tables, root=root, report=[1]), patch.dict(
                tables.e2, output=lambda path: nullcontext(stream)):
            row, = tables.rows(16, "touch", 1, 0.1)
            tables.write("seeds.csv", [row])
        stream.seek(0)
        saved, = csv.DictReader(stream)
        self.assertEqual(row["sticking_used_per_pair"], 36/16, "MISMATCH prefix labels")
        self.assertEqual(row["sticking_idle_per_map"], 12)
        self.assertEqual(saved["sticking_touch_per_map"], "", "MISMATCH fixed blank")
        self.assertEqual([(k, v) for k, v in row.items() if k.endswith("_count")],
                         [("first_count", 100), ("quarter_count", 200),
                          ("one_count", 300), ("later_count", 39390)], "MISMATCH gap order")
        self.assertEqual([row[k+"_item"] for k in ("first", "quarter", "one", "later")],
                         [0.1, 0.2, 0.3, 0.4], "MISMATCH gap errors")

    def test_scoring(self):
        b = dict(steps=1048576, samples=5243, convention=dict(head=0.2),
                 sticking=dict(head=0.08), coin=0, D=0.12, gaps=[[40000, 0]])
        s.validate(16, "pair", b)
        with self.assertRaisesRegex(ValueError, "MISMATCH scoring"):
            s.validate(16, "pair", dict(b, D=0.1))


if __name__ == "__main__":
    unittest.main()
