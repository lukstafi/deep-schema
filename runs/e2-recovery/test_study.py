"""Exact fixtures only. No learner jobs or output files."""
import unittest
from unittest.mock import Mock, patch

import study as s


class Study(unittest.TestCase):
    def test_seeds(self):
        for bad in (20031, 20041, 20101):
            with self.assertRaisesRegex(ValueError, "MISMATCH seed", msg="MISMATCH seed"):
                s.check_seeds(s.settings["choose"], [bad, 20052, 20053, 20054, 20055])

    def test_choice(self):
        def scored(d):
            return dict(blocks=[dict(selection=d)])

        runs = [dict(a=scored(0.2), b=scored(0.1), c=None),
                dict(a=scored(0.2), b=scored(0.3), c=scored(0.0))]
        self.assertEqual(s.best(dict(a=1, b=2, c=3), runs)["winner"], "a", "MISMATCH choice")
        for code, clean in (("old", True), ("new", False)):
            with self.assertRaisesRegex(ValueError, "MISMATCH commit", msg="MISMATCH gate"):
                s.committed(dict(code="new"), code, clean)

    def test_failure(self):
        failed = dict(failed=17, blocks=[])
        runs = [(1, dict(idle=failed, key=failed))]
        with patch.object(s, "write") as write:
            s.tables(runs)
        rows, summary = [call.args[1] for call in write.call_args_list]
        self.assertEqual(rows[0], dict(seed=1, arm="idle", failed_at=17))
        self.assertEqual(summary[0], dict(arm="idle", failed=1), "MISMATCH failure")

    def test_score(self):
        b = dict(steps=s.steps, samples=20972, convention=dict(head=0.25),
                 sticking=dict(head=0.5), coin=0, D=0.25, gaps=[[160000, 0]])
        s.supplied["validate"](64, "plain", b)
        with self.assertRaisesRegex(ValueError, "MISMATCH scoring", msg="MISMATCH score"):
            s.supplied["validate"](64, "plain", dict(b, D=0.125))

    def test_anchor(self):
        with self.assertRaisesRegex(ValueError, "MISMATCH shared"):
            s.anchor(20031, "plain", "wrong", {})

    def test_fresh_groups(self):
        def fake(phase, seed, jobs, resume):
            self.assertFalse(resume, "MISMATCH fresh grouping")
            return {k: dict(blocks=[dict(selection=0.1)]) for k in jobs}

        with patch.object(s, "batch", fake), patch.object(s, "save"), patch.object(
                s, "code", "test", create=True):
            s.choose(False, False)

    def test_resume(self):
        path = Mock()
        path.is_symlink.return_value = False
        path.stat.return_value.st_nlink = 1
        path.read_text.return_value = '{"inputs":"a","result":{},"checksum":"wrong"}'
        self.assertIsNone(s.e2["reusable"](path, "a"))


if __name__ == "__main__":
    unittest.main()
