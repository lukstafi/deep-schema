"""Check pairing and completeness on hand-built E1 records.

Read the three table modules and their fixed settings. The fixtures use
only in-memory seed dictionaries and CSV rows. The table runners, saved
scores and learner binaries stay outside these checks.
"""

import io
import os
from pathlib import Path
import runpy
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]


class TableChecks(unittest.TestCase):
    def test_startup_truncated_arm(self):
        startup = runpy.run_path(str(ROOT / "runs/e1-startup/table.py"))
        design = startup["design"]
        affected, healthy, *_ = design["shares"]
        event = {"kind": "dependent", "path": "fr", "requests": 1,
                 "since_change": 512}

        def arm(*, failed=None, events=()):
            return {"failed": failed, "events": events, "candidates": [], "T": None,
                    "test_updates": 512, "test_fits": 512, "half": {"host": 0.01}}

        def seed(truncated):
            arms = {name: arm(events=[event]) for name in startup["names"]}
            if truncated:
                arms[f"delayed128/{affected}"] = arm(failed=400)
                arms[f"delayed128/{healthy}"] = arm()
            return {"arms": arms}

        lines = startup["table"]([seed(True), seed(False)]).splitlines()
        shares = {line.split(",", 1)[0]: line for line in lines if line.startswith("Share ")}
        for share in design["shares"]:
            with self.subTest(share=share):
                expected = ("complete seeds 1/2, failures delayed128 1" if share == affected
                            else "complete seeds 2/2, failures none")
                key = f"Share {share}"
                self.assertEqual(shares.get(key), f"{key}, {expected}",
                                 f"MISMATCH seed eligibility for share {share}")
        columns = lines[1].split()
        for share, expected in ((affected, ["0", "0"]), (healthy, ["1", "0"])):
            with self.subTest(share=share):
                label = f"delayed128/{share}"
                row = next(line.split() for line in lines if line.startswith(label + " "))
                # Lost and gained compare paths with the frozen arm within seed.
                self.assertEqual([row[columns.index(k)] for k in ("lost", "gained")],
                                 expected, f"MISMATCH paired paths for {label}")

    def test_legacy_stream_digests(self):
        from paired import legacy_pairs

        head = {"reads": "current observation", "question": "then r, see 1", "lambda": 0}
        manifest = {"arms": [dict(head, step_size="1/n", correction=False,
                                  d_settles_by_first_action={"f": 0.01})]}

        def paired(td_digest):
            rows = io.StringIO(
                "seed,stream_digest_md5,reads,question,lambda,step_size,d_f\n"
                "1,stream-a,current observation,\"then r, see 1\",0,1/n,0.02\n"
                f"1,{td_digest},current observation,\"then r, see 1\",0,1/n (TD),0.03\n"
            )
            return legacy_pairs(rows, manifest)

        self.assertEqual(paired("stream-a")[head["reads"], "f"], [(0.02, 0.03, 0.01)])
        with self.assertRaisesRegex(ValueError, "missing or unmatched streams for seed 1",
                                    msg="MISMATCH digest guard accepted different streams"):
            paired("stream-b")

    def test_settling_missing_checkpoint_arm(self):
        from settling import HEADS, checkpoint_arms

        arms = [{"reads": reads, "correction": correction, "lambda": 0, "step_size": "1/n"}
                for reads, correction in HEADS]
        run = {"seed": 1, "steps": 100000, "arms": arms}
        self.assertEqual(set(checkpoint_arms(run)), set(HEADS))
        with self.assertRaisesRegex(ValueError, "incomplete or unexpected arms for seed 1",
                                    msg="MISMATCH checkpoint guard accepted a missing arm"):
            checkpoint_arms(dict(run, arms=arms[:-1]))


if __name__ == "__main__":
    os.chdir(ROOT)
    sys.path.insert(0, str(ROOT / "runs/e1-given"))
    unittest.main()
