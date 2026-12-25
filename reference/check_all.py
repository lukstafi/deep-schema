"""Run every reference script and report which ones failed.

By default only the exact checks run: arithmetic, enumeration and
closed forms, with no seed and no tolerance of their own. That is what
continuous integration runs. `--simulate` adds the workshop simulation
and the statistics that exist only as its output.

Run: python3 reference/check_all.py
     python3 reference/check_all.py --simulate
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
    command = [sys.executable, os.path.join(here, name)]
    if name == "workshop.py" and "--simulate" in sys.argv[1:]:
        command.append("--simulate")
    result = subprocess.run(command)
    if result.returncode != 0:
        failed.append(name)
if failed:
    print("FAILED: " + ", ".join(failed))
    sys.exit(1)
print("every reference script reproduced its documented values")
