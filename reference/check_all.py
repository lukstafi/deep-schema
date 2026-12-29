"""Run the reference figures and compare the E4 text with its saved records.

Continuous integration runs the arithmetic, enumeration, closed forms
and saved-record comparisons, including E0's tables and E2 item steps,
plus the offline E1 table fixtures. `--simulate` also runs the seeded workshop
simulation.

Run: python3 reference/check_all.py
     python3 reference/check_all.py --simulate
"""

import os
import subprocess
import sys

SCRIPTS = ["gq_door.py", "flip.py", "float_reset.py", "workshop.py",
           "drawer_game.py", "e4.py", "e0_tables.py",
           "e1_tables.py", "e2_steps.py"]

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
print("all reference checks passed")
