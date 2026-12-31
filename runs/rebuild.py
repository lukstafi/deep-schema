"""Write the choices, tables and verdicts of one workshop study again from the records in its
folder, with the study's own functions. No learner runs. recheck.py calls this in a clone, where
the results of a replay stand in the records. Do not run it in a checkout that you work in.

Each study reads its own records here and refuses one whose command is not the one that it asks for
now. The readers below also refuse a result that the study's own runner refuses. Left out are the checks that hold one study against the records of another, digit for digit:
they say whether a program repeats, which a replay says itself.

    python3 -B runs/rebuild.py STUDY
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

exe = "_build/default/bin/e2.exe"


def module(name, path):
    """A study's own module, under a name that its neighbours may import."""
    sys.path.insert(0, str(Path(path).parent))
    spec = importlib.util.spec_from_file_location(name, path)
    sys.modules[name] = own = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(own)
    return own


def saved(path, command):
    record = json.loads(path.read_text())
    if record["command"] != list(command):
        raise ValueError(f"MISMATCH {path} has another command than the study asks for")
    return record["result"]


def recorded(data, folders):
    """Two studies make streams again. Refuse one that is not the recorded one."""
    streams = [json.loads((folder / "stream.json").read_text()) for folder in folders]
    if hashlib.sha256(data).hexdigest() not in {stream.get("result", stream)["sha256"] for stream in streams}:
        raise ValueError(f"MISMATCH the program makes another stream than that of {folders[0]}")
    return data


def main_of(study, *words):
    """Run a study's own main."""
    sys.argv = ["study.py", *words]
    study.main()


def climbing(climb):
    """Let every study that uses the late climb's runner read its records instead."""
    climb.commit = climb.code = climb.compiler = None

    def batch(phase, n, seed, jobs, resume):
        out = {name: saved(climb.root / phase / f"{n}-{seed}" / f"{name}.json", command) for name, command in jobs.items()}
        for name, r in out.items():
            if r["failed"] is None:
                climb.supplied["validate"](n, name, r["blocks"][0])
        return out
    climb.batch = batch


def window(result, steps):
    """The check of a result in the runner of e2."""
    if result["failed"] is None and result["selection_samples"] != (steps - steps//2 + 99)//100:
        raise ValueError("MISMATCH selection window")
    return result


def recovery():
    s = module("study", "runs/e2-recovery/study.py")
    s.code = None

    def batch(phase, seed, jobs, resume):
        out = {name: saved(s.root / phase / str(seed) / f"{name}.json", command) for name, command in jobs.items()}
        for name, r in out.items():
            if r["failed"] is None:
                s.supplied["validate"](64, name, r["blocks"][0])
            elif phase != "report":
                if name in ("plain", "pair"):
                    raise ValueError("MISMATCH incomplete comparison")
                out[name] = None
        return out
    s.batch = batch
    s.choose(False, True)
    choice = json.loads(s.selection.read_text())
    s.tables([(seed, s.batch("report", seed, s.comparisons(seed, choice), True)) for seed in s.settings["report"]])


def climb():
    s = module("study", "runs/e2-climb/study.py")
    climbing(s)
    s.anchor = lambda *_: None
    s.choose(False, True)
    s.tables(True, json.loads(s.selection.read_text())["fit"]["parameters"])


def grouping():
    s = module("study", "runs/e2-grouping/study.py")
    climbing(s.climb)
    s.counted = lambda phase, n, seed, waits, rules: saved(
        s.root / phase / f"{n}-{seed}" / "count.json", [s.exe, str(n), str(seed), ",".join(map(str, waits)), *rules])
    masks = s.same_masks
    s.same_masks = lambda n, data, *others: masks(n, recorded(data, sorted((s.root / "report").glob(f"{n}-*"))), *others)
    s.choose(True)
    s.tables(json.loads(s.selection.read_text())["winner"], True)


def found():
    s = module("study", "runs/e2-found/study.py")
    climbing(s.climb)
    for phase in ("pilot", "report"):
        main_of(s, "--phase", phase, "--resume")


def heads():
    s = module("study", "runs/e2-heads/study.py")
    climbing(s.climb)
    s.climb.recovery["saved"] = lambda selection, *_: json.loads(selection.read_text())
    s.anchor = lambda *_: None
    for phase in ("choose", "report"):
        main_of(s, "--phase", phase, "--resume")


def clock():
    s = module("study", "runs/e2-clock/study.py")
    s.anchor = lambda *_: None

    def batch(phase, n, seed, resume):
        folder = s.root / phase / f"{n}-{seed}"
        data = recorded(subprocess.check_output([exe, "--generate", str(n), "4", str(seed), str(65536*n)]), [folder])
        return {name: saved(folder / f"{name}.json", command) for name, command in s.arms(n, seed).items()}, data
    s.batch = batch
    for phase in ("choose", "report"):
        main_of(s, "--phase", phase, "--resume")


def reach():
    s = module("reach", "runs/e2-reach/reach.py")

    def job(stream, spec):
        n, group, seed, steps, _, folder = stream
        q, source, mode, cap, head, item, step = spec
        command = map(str, [exe, n, group, seed, steps, source, mode, cap, head, item, step, s.study.thresholds[n]])
        return None, window(saved(folder / f"{q}-{source}-{mode}-{head}-{item}-{step}.json", command), steps)
    s.study.job = job
    s.generate = lambda seed: (s.n, s.group, seed, s.steps, None, s.root / str(seed))
    main_of(s)


def confirmation():
    s = module("study", "runs/e2/study.py")
    s.args, s.thresholds = argparse.Namespace(phase="confirmation", seeds=None), s.pins()

    def batch(phase, n, group, seed, steps, jobs):
        out = []
        for spec in jobs:
            q, source, mode, cap, head, item, step = spec
            command = map(str, [s.exe, n, group, seed, steps, source, mode, cap, head, item, step, s.thresholds[n]])
            result = saved(s.root / phase / f"{n}-{group}-{seed}" / f"{q}-{source}-{mode}-{head}-{item}-{step}.json", command)
            window(result, steps).pop("blocks")
            out.append(((n, group, seed, *spec), result))
        return out
    s.batch = batch
    s.full(s.config["selected"])


def supplied():
    s = module("study", "runs/e2-supplied/study.py")

    def batch(n, seed, jobs, phase, resume, pool):
        folder, unit = s.root / phase / f"{n}-{seed}", 65536*n
        out = {(arm, step): saved(folder / f"{arm}-{step}.json", map(str, [exe, "--supplied", n, seed, unit*length, arm, step]))
               for (arm, step), length in jobs.items()}
        for (arm, _), r in out.items():
            for block in r["blocks"]:
                s.validate(n, arm, block)
        return out
    s.batch = batch
    s.study(argparse.Namespace(phase="all", resume=True), None)


def tables(study):
    """Three later studies write their tables from the records already. The series of e2-copies ran
    the arms of the committed choice, so its tables read that one, whatever the trial gives now."""
    def run():
        choice = Path("runs", study, "selection.json")
        subprocess.run([sys.executable, "-B", f"runs/{study}/tables.py", "--phase", "trial"], check=True)
        own = choice.read_text() if choice.exists() else None
        if own:
            choice.write_bytes(subprocess.check_output(["git", "show", f"HEAD:{choice}"]))
        subprocess.run([sys.executable, "-B", f"runs/{study}/tables.py", "--phase", "series"], check=True)
        if own:
            choice.write_text(own)
    return run


def change():
    """The study of the change has one table more, which its frozen tables.py does not write."""
    tables("e2-change")()
    subprocess.run([sys.executable, "-B", "runs/e2-change/groups.py"], check=True)


studies = {"e2-recovery": recovery, "e2-climb": climb, "e2-grouping": grouping, "e2-reach": reach, "e2-found": found, "e2-heads": heads,
           "e2-clock": clock, "e2/confirmation": confirmation, "e2-supplied": supplied,
           "e2-change": change, **{study: tables(study) for study in ("e2-fresh", "e2-copies")}}
# Tables that read no arm, so that no replay can move them. This one counts pulls of the streams.
no_arm = {"e2-change": ("looks.csv",)}
# Studies that no replay with --keep covers, and why. Every other study of the workshop is above.
left_out = {**dict.fromkeys(("e2-256", "e2-centre", "e2-search", "e2-constant", "e2-shrink", "e2-lean"), "its own replay has no stream beside it"),
            **dict.fromkeys(("e2-pair", "e2-again"), "it saved no stream.json"), "e2-wait": "its arms read only parts of its streams",
            "e2-look": "its tables make streams and learn on them, and it has no verdict",
            "e2-wrong": "its tables also count the wrong pulls of seven other studies, and it has no verdict",
            "e2": "check.py --replay takes only its confirmation, whose name is e2/confirmation"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("study", choices=studies)
    studies[parser.parse_args().study]()
