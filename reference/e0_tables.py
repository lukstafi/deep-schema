"""Rebuild E0's two tables from the committed seed records alone.

Copy the records, their settings and the table scripts to a temporary
directory with no checkout around it. Run the table script there with an
empty PATH, so that neither Dune nor Git can help, and compare its tables
with the committed ones. The checkout is only read.
"""

from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
RECORDS = "runs/e0-td-net"


class OfflineChecks(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.copy = Path(folder.name)
        (self.copy / "runs/e1-items").mkdir(parents=True)
        shutil.copy(ROOT / "runs/e1-items/table.py", self.copy / "runs/e1-items")
        shutil.copytree(ROOT / RECORDS, self.copy / RECORDS,
                        ignore=shutil.ignore_patterns("*.txt", "__pycache__"))

    def rebuild(self, *options):
        return subprocess.run(
            [sys.executable, f"{RECORDS}/table.py", "--offline", *options], cwd=self.copy,
            env={"PATH": ""}, capture_output=True, text=True)

    def test_tables(self):
        for name, options in (("table.txt", []), ("retention.txt", ["--retention"])):
            with self.subTest(name=name):
                result = self.rebuild(*options)
                self.assertEqual(result.returncode, 0, f"MISMATCH {result.stderr}")
                self.assertEqual((self.copy / RECORDS / name).read_text(),
                                 (ROOT / RECORDS / name).read_text(),
                                 f"MISMATCH {name} differs from its seed records")

    def test_incomplete_records(self):
        path = self.copy / RECORDS / "69002.json"
        text = path.read_text()
        for reason, change in (("missing or incomplete", text[:-100]),
                               ("KeyError", text.replace("before_first_reset", "early")),
                               ("several commits", text.replace('"commit": "', '"commit": "0'))):
            with self.subTest(reason=reason):
                path.write_text(change)
                result = self.rebuild("--retention")
                self.assertNotEqual(result.returncode, 0, f"MISMATCH accepted {reason}")
                self.assertIn(reason, result.stderr, "MISMATCH wrong refusal")
                self.assertFalse((self.copy / RECORDS / "retention.txt").exists())

    def test_mixed_development(self):
        path = self.copy / RECORDS / "55031.json"
        path.write_text(path.read_text().replace('"commit": "', '"commit": "0'))
        result = self.rebuild("--develop")
        self.assertNotEqual(result.returncode, 0, "MISMATCH pooled two development commits")
        self.assertIn("several commits", result.stderr, "MISMATCH wrong refusal")
        self.assertEqual(result.stdout, "", "MISMATCH printed a selection from two commits")


if __name__ == "__main__":
    unittest.main()
