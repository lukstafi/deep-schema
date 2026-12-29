"""Check pairing and completeness on hand-built E1 records.

Read the table and comparison modules and their fixed settings. The fixtures use
only in-memory seed dictionaries and CSV rows, except that the check of the
chain's seed cache writes to a temporary directory. The table runners, saved
scores and learner binaries stay outside these checks.
"""

from contextlib import redirect_stdout
import io
import os
from pathlib import Path
import platform
import runpy
import sys
import tempfile
from types import SimpleNamespace
import unittest


ROOT = Path(__file__).resolve().parents[1]


class TableChecks(unittest.TestCase):
    def test_cell_hosts(self):
        hosts = runpy.run_path(str(ROOT / "runs/e1-cells/table.py"))["hosts"]
        runs = [{"host": "b"}, {}, {"host": "a"}, {"host": "b"}]
        self.assertEqual(hosts(runs), "Seeds by host: a 1, b 2, archived (no host) 1",
                         "MISMATCH pooled or archived seeds")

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


class CacheChecks(unittest.TestCase):
    def test_restart(self):
        chain = runpy.run_path("runs/e1-chain/table.py")
        settings = dict(version=1, gru_step=0.3)
        made = []

        def study(folder, commit="a", settings=settings, job="--seed", stop=None):
            def produce(seed):
                if seed == stop:
                    raise KeyboardInterrupt
                made.append(seed)
                return dict(seed=seed, score=seed / 3)

            cache = Path(folder), chain["identity"](commit, settings)
            return [chain["keep"](cache, f"flip-{seed}", [job, seed], lambda: produce(seed))
                    for seed in (1, 2, 3)]

        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(KeyboardInterrupt):
                study(folder, stop=3)
            records = study(folder)
            self.assertEqual(made, [1, 2, 3], "MISMATCH restart repeated or lost a seed")
            self.assertEqual(records, [dict(seed=s, score=s / 3) for s in (1, 2, 3)],
                             "MISMATCH cached record changed")
            # The one-seed pilot is a finished seed like the others.
            commands = []
            chain["single_pilot"].__globals__["subprocess"] = SimpleNamespace(
                check_output=lambda cmd, text: commands.append(cmd) or "block means")
            cache = Path(folder), chain["identity"]("a", settings)
            self.assertEqual([chain["single_pilot"](cache) for _ in range(2)], ["block means"] * 2)
            self.assertEqual(len(commands), 1, "MISMATCH restart repeated the one-seed pilot")
            for change in (dict(commit="b"), dict(settings=dict(settings, gru_step=0.1)),
                           dict(job="--other")):
                with (self.subTest(change=change),
                      self.assertRaisesRegex(ValueError, "belongs to another run",
                                             msg=f"MISMATCH cache served {change}")):
                    study(folder, **change)
            chain["identity"].__globals__["platform"] = SimpleNamespace(
                node=lambda: "elsewhere", python_version=platform.python_version)
            with self.assertRaisesRegex(ValueError, "belongs to another run",
                                        msg="MISMATCH cache served another host"):
                study(folder)
            self.assertEqual(made, [1, 2, 3], "MISMATCH refused run produced a seed")


class ChainChecks(unittest.TestCase):
    def setUp(self):
        from compare import Comparison
        self.check = Comparison(same_host=False)

    def test_decisions(self):
        event = dict(at=1000, path="r", share=0.25, requests=2)
        arm = dict(name="growth", failed=None, T=2000, events=[event])
        for change in (dict(failed=0), dict(T=3000), dict(events=[]),
                       dict(events=[event, event]), dict(events=[dict(event, path="l")]),
                       dict(events=[dict(event, at=2000)]), dict(events=[dict(event, requests=1)])):
            with self.subTest(change=change):
                self.check.errors.clear()
                self.check.manifest("flip", {"arms": [arm]}, {"arms": [dict(arm, **change)]})
                self.assertTrue(self.check.errors, f"MISMATCH accepted decision {change}")

    def test_scores(self):
        def arm(winner, candidate):
            return dict(events=[dict(at=1000, path="r", share=winner)],
                        candidates=[dict(path="lr", share=candidate)])

        self.check.manifest("flip", arm(0.25, -1e20), arm(0.25 + 1e-15, -2e20))
        self.assertFalse(self.check.score_errors)
        self.assertEqual(len(self.check.changes["ordinary scores"]), 1)
        self.assertEqual(self.check.changes["unstable candidates"][0][0], 1e20)
        self.check.manifest("flip", arm(0.25, 0.1), arm(0.25 + 1e-10, -2e20))
        self.assertEqual(len(self.check.score_errors), 2, "MISMATCH accepted changed scores")

    def test_failed_blocks(self):
        old = "seed,source,metric,1,2\n12,given,mean,1e170,\n"
        new = "seed,source,metric,1,2\n12,given,mean,2e170,\n"
        self.check.rows("long-blocks.csv", old, new, {("12", "given")})
        self.assertFalse(self.check.score_errors)
        self.assertEqual(self.check.changes["failed runs"][0][0], 1e170)
        self.check.rows("long-blocks.csv", old, new, {("12", "other")})
        self.assertTrue(self.check.score_errors, "MISMATCH exempted a healthy arm")

    def test_exact_fields(self):
        for name, column, old, new in (("verdicts", "local", "", "1"),
                                        ("seeds", "failed", "331", "332"),
                                        ("events", "support", "512", "511"),
                                        ("seeds", "item0", "", "0")):
            with self.subTest(column=column):
                self.check.errors.clear()
                header = f"seed,source,{column}\n1,growth,"
                if name == "events":
                    header = f"seed,source,at,path,{column}\n1,growth,1000,r,"
                self.check.rows(f"flip-{name}.csv", header + old, header + new, set())
                self.assertTrue(self.check.errors, f"MISMATCH accepted change to {column}")

    def test_row_count(self):
        rows = "seed,local\n1,1000\n"
        for other in ("seed,local\n", rows + "1,1000\n"):
            self.check.errors.clear()
            self.check.rows("flip-verdicts.csv", rows, other, set())
            self.assertTrue(self.check.errors, "MISMATCH accepted different row counts")

    def reports_only(self, change):
        """One score changed before the missing creation. Shifted pairs would add more."""
        with redirect_stdout(io.StringIO()) as output:
            self.assertEqual(self.check.report(), 1)
        report = output.getvalue()
        self.assertIn(f"Score mismatches: 1\nMISMATCH {change}\n", report,
                      "MISMATCH lost the score change before the missing creation, "
                      "or scored misaligned creations")
        self.assertIn("ordinary scores: 1 differences", report)

    def test_deleted_csv_creation(self):
        header = "seed,source,at,path,share\n"
        later = "1,growth,2000,l,0.2\n2,growth,1000,r,0.6\n"
        old = header + "1,growth,500,u,0.3\n1,growth,1000,r,0.9\n" + later
        self.check.rows("flip-events.csv", old, header + "1,growth,500,u,0.4\n" + later, set())
        self.assertIn("flip-events.csv:3: different creation", " ".join(self.check.errors))
        self.assertIn("flip-events.csv:5: extra or missing row", self.check.errors,
                      "MISMATCH lost row count after a creation mismatch")
        self.reports_only("flip-events.csv:2 share: 0.3 -> 0.4")

    def test_deleted_manifest_creation(self):
        kept, first = dict(at=500, path="d", share=0.3), dict(at=1000, path="r", share=0.9)
        later = [dict(at=2000, path="l", share=0.2), dict(at=3000, path="u", share=0.6)]
        self.check.manifest("flip", {"events": [kept, first, *later]},
                            {"events": [dict(kept, share=0.4), *later]})
        self.assertIn("flip.events: 4 records -> 3", self.check.errors)
        self.reports_only("flip.events[0](d).share: 0.3 -> 0.4")

    def test_manifest_creation_missing_identity(self):
        old = dict(events=[dict(at=1000, path="r", share=0.9)], T=2000)
        new = dict(events=[dict(at=1000, share=0.2)], T=3000)
        self.check.manifest("flip", old, new)
        self.assertIn("flip.events[0]: different or missing identity ('at', 'path'): "
                      "(1000, 'r') -> (1000, None)", self.check.errors)
        self.assertIn("flip.T: 2000 -> 3000", self.check.errors)

    def test_missing_creation_shifts_candidates(self):
        winner = dict(at=1000, path="ul", share=0.1)
        first = dict(path="lr", share=-2)
        child = dict(path="lur", share=-8e12)
        later = dict(path="rur", share=0.2)
        old = dict(events=[winner], candidates=[first, child, later])
        new = dict(events=[], candidates=[first, dict(path="ul", share=0.1), child, later])
        self.check.manifest("flip", old, new)
        self.assertFalse(self.check.changes["ordinary scores"],
                         "MISMATCH scored different candidate paths")
        self.assertIn("flip.candidates[1]: different or missing identity ('path',): "
                      "('lur',) -> ('ul',)", self.check.errors)

    def test_changed_run_report(self):
        for i in range(9):
            self.check.score(f"score {i}", 0, 1e-9)
        rows = "seed,source,at,path,share\n"
        self.check.rows("flip-events.csv", rows + "1,growth,1000,r,0.5\n", rows, set())
        self.check.manifest("flip", {"T": 1000}, {"T": 2000})
        with redirect_stdout(io.StringIO()) as output:
            self.assertEqual(self.check.report(), 1)
        report = output.getvalue()
        for detail in ("Exact mismatches: 2", "extra or missing row", "flip.T: 1000 -> 2000",
                       "Score mismatches: 9", "score 0", "ordinary scores: 9",
                       "unstable candidates: 0", "failed runs: 0"):
            self.assertIn(detail, report, f"MISMATCH incomplete report, missing {detail}")

    def test_relative_change(self):
        self.check.score("large", -1e20, -2e20, candidate=True)
        self.check.score("moderate", -2, -50, candidate=True)
        self.check.score("block", 4, 6, failed=True)
        with redirect_stdout(io.StringIO()) as output:
            self.assertEqual(self.check.report(), 0)
        report = output.getvalue()
        for detail in ("largest |change| 1e+20 at large", "relative change 24 at moderate",
                       "relative change 0.5 at block"):
            self.assertIn(detail, report, f"MISMATCH missing diagnostic {detail}")

    def test_same_host(self):
        self.check.same_host = True
        self.check.score("ordinary", 0, 1e-15)
        self.check.score("candidate", -100, -101, candidate=True)
        self.check.score("failed", 1e170, 2e170, failed=True)
        self.assertEqual(len(self.check.score_errors), 3, "MISMATCH accepted same-host drift")

    def test_commands(self):
        def run(prefix, seed):
            return dict(runs=[dict(world="flip", seed=1,
                                   command=f"'{prefix}/default/bin/e1_chain.exe' --seed {seed}")])
        old = run("_build", 1)
        self.check.manifest("flip", old, run("my build", 1))
        self.assertFalse(self.check.errors)
        self.check.manifest("flip", old, run("my build", 2))
        self.assertTrue(self.check.errors, "MISMATCH ignored seed argument")

    def test_rounded_summary(self):
        self.check.text("flip.txt", "6.8e-31", "6.9e-31")
        self.assertFalse(self.check.errors)
        self.check.text("flip.txt", "6.8e-31", "")
        self.check.text("pilot.txt", "0.2", "0.3")
        self.assertEqual(len(self.check.errors), 2, "MISMATCH missing summary or pilot")
        header = "seed,source,item0\n1,given/4/0/decay,"
        self.check.rows("long-seeds.csv", header + "0.00119999999999", header + "0.0012", set())
        self.assertEqual(len(self.check.errors), 3, "MISMATCH lost threshold crossing")


if __name__ == "__main__":
    os.chdir(ROOT)
    sys.path.insert(0, str(ROOT / "runs/e1-given"))
    sys.path.insert(0, str(ROOT / "runs/e1-chain"))
    unittest.main()
