"""Run the learner that removes copies beside today's learner and the handed items, at 16 and
64 drawers. This script only runs learners and saves what they print. tables.py chooses the
rule on the trial seeds and applies the test of settings.json to the series.

The runner is that of runs/e2-fresh/study.py with this study's folder, seeds and arms. The
head of that file says what it reads, writes, keeps and refuses, and here it writes in
runs/e2-copies only. The series needs selection.json, because it runs the chosen rule alone.
"""
import importlib.util
import json
from pathlib import Path

spec = importlib.util.spec_from_file_location("fresh", "runs/e2-fresh/study.py")
fresh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fresh)
root = fresh.root = fresh.directory(Path("runs/e2-copies"))
settings = json.loads((root / "settings.json").read_text())
sizes, limits, old = fresh.sizes, ("half", "wide"), ("supplied", "found-half", "found-wide")
arms = fresh.arms = tuple(settings["arms"])
for own in fresh.settings["commands"].values():
    own.update({f"{rule}-{limit}": f"{own[f'found-{limit}']} {word}" for rule, word in settings["added"].items() for limit in limits})
fresh.inputs += ["runs/e2-fresh/trial", *(str(root / p) for p in ("settings.json", "study.py", "tables.py", "check.py", "regenerate.sh"))]


def seeds(phase):
    if settings["trial"] != [20031, 20032, 20033] or settings["series"] != [20231, 20240]:
        raise ValueError("MISMATCH seeds")
    first, last = settings["series"]
    return settings["trial"] if phase == "trial" else list(range(first, last+1))


def ran(phase):
    """The arms of a phase."""
    if phase == "trial":
        return arms
    if fresh.git("status", "--porcelain", "--", str(root / "selection.json")):
        raise ValueError("MISMATCH commit selection.json first")
    winner = json.loads((root / "selection.json").read_text())["winner"]
    return (*old, *(f"{winner}-{limit}" for limit in limits))


def jobs(phase):
    """Every run as size, seed, arm and length, the longest first."""
    out = [(n, seed, arm, 65536*n) for n in sizes for seed in seeds(phase) for arm in ran(phase)]
    return sorted(out, key=lambda job: (-job[0], job[2] == "supplied", job))


def repeats(job, result):
    """On the trial seeds the arms without a new rule have run before and must repeat."""
    n, seed, arm, _ = job
    if arm in old:
        before = json.loads(Path(f"runs/e2-fresh/trial/{n}-{seed}/{arm}.json").read_text())
        if fresh.plain(before["result"]) != fresh.plain(result):
            raise ValueError(f"MISMATCH record of {arm} on {n}-{seed}")


fresh.seeds, fresh.jobs, fresh.repeats = seeds, jobs, repeats
fresh.check_commands = lambda: None

if __name__ == "__main__":
    fresh.main()
