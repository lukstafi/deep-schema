"""Hand checks and frozen replay inventory, no learners or files written."""
import unittest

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

    def test_scoring(self):
        b = dict(steps=1048576, samples=5243, convention=dict(head=0.2),
                 sticking=dict(head=0.08), coin=0, D=0.12, gaps=[[40000, 0]])
        s.validate(16, "pair", b)
        with self.assertRaisesRegex(ValueError, "MISMATCH scoring"):
            s.validate(16, "pair", dict(b, D=0.1))


if __name__ == "__main__":
    unittest.main()
