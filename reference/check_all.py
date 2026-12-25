"""Run every reference script and report which ones failed.

Run: python3 reference/check_all.py
"""

import os
import subprocess
import sys

SCRIPTS = ["gq_door.py", "flip.py", "float_reset.py", "workshop.py",
           "drawer_game.py"]

here = os.path.dirname(os.path.abspath(__file__))
failed = []
for name in SCRIPTS:
    print(f"== {name}", flush=True)
    result = subprocess.run([sys.executable, os.path.join(here, name)])
    if result.returncode != 0:
        failed.append(name)
if failed:
    print("FAILED: " + ", ".join(failed))
    sys.exit(1)
print("every reference script reproduced its documented values")
