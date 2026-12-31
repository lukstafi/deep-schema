"""What check_all.py runs and when it fails. Made-up hand checks run in a folder of their own, with a
shell script in the place of dune. No learner runs and nothing is written elsewhere."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

here = Path(__file__).resolve().parent
good, bad = "print('fine')\n", "import sys\nprint('the reason', file=sys.stderr)\nsys.exit(3)\n"


class Parts(unittest.TestCase):
    def says(self, files, status=0, build=0):
        """The output of check_all.py on these files, after holding its status. The programs of a build
        that goes elsewhere are not those that the checks run, so the script must not pass that on."""
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name, text in files.items():
                (root / "runs" / name).parent.mkdir(parents=True, exist_ok=True)
                (root / "runs" / name).write_text(text)
            (root / "runs").mkdir(exist_ok=True)
            shutil.copy(here / "check_all.py", root / "runs")
            dune = root / "bin/dune"
            dune.parent.mkdir()
            dune.write_text(f'#!/bin/sh\n[ -z "$DUNE_BUILD_DIR" ] || exit 9\nexit {build}\n')
            dune.chmod(0o755)
            done = subprocess.run([sys.executable, "-B", str(root / "runs/check_all.py")], capture_output=True, text=True,
                                  env=dict(os.environ, DUNE_BUILD_DIR="elsewhere", PATH=f"{dune.parent}{os.pathsep}{os.environ['PATH']}"))
        self.assertEqual(done.returncode, status, f"MISMATCH status\n{done.stdout}{done.stderr}")
        return done.stdout + done.stderr

    def test_all_pass(self):
        out = self.says({"test_a.py": good, "e9/test_study.py": good, "e9/study.py": bad, "e9/deep/test_no.py": bad})
        for name in ("runs/test_a.py", "runs/e9/test_study.py"):
            self.assertIn(f"== {name}\nfine\n== passed", out, "MISMATCH what ran")
        self.assertIn("all 2 files of hand checks passed", out, "MISMATCH what ran")

    def test_one_fails(self):
        out = self.says({"test_a.py": bad, "e8/test_check.py": good, "e9/test_study.py": bad}, 1)
        self.assertIn("== runs/test_a.py\nthe reason\n== FAILED with status 3", out, "MISMATCH a failure")
        self.assertIn("== runs/e8/test_check.py\nfine\n== passed", out, "MISMATCH the others go on")
        self.assertIn("FAILED 2 of 3: runs/e9/test_study.py runs/test_a.py", out, "MISMATCH the names of those that failed")

    def test_nothing_ran(self):
        self.assertIn("no hand check found", self.says({}, 1), "MISMATCH an empty folder")
        out = self.says({"test_a.py": good}, 1, build=1)
        self.assertIn("dune build, so no hand check ran", out, "MISMATCH a failed build")
        self.assertNotIn("fine", out, "MISMATCH a check of an old build")

    def test_here(self):
        """The checks of a study lie directly in its folder, where check_all.py looks."""
        self.assertEqual({p for p in here.rglob("test_*.py")}, {*here.glob("test_*.py"), *here.glob("*/test_*.py")},
                         "MISMATCH a hand check that check_all.py does not find")


if __name__ == "__main__":
    unittest.main()
