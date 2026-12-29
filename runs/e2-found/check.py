"""Rebuild every item's watch in runs/e2-found from the streams, without the OCaml code.
For each recorded item take its host and admission, find its next labels in the stream,
count the last outcomes in the window before each, and judge every pull from the
definition in docs/experiments.md. Compare the step of the look, the labels before and
after it and the pulls chosen. No learner runs.

Reads the fixed records of one phase and writes nothing. The only arguments are the phase
and a size. Runs only the generator built in this checkout.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
from pathlib import Path
import runpy
import subprocess

root = Path("runs/e2-found")
generator = "_build/default/bin/e2.exe"
judge = runpy.run_path("runs/e2-grouping/check.py")["judge"]


def look(data, host, born, labels, window):
    """The labels before the look, what followed each recent last pair, and the look's step."""
    outcomes, after = [], {}
    for t in range(born+1, len(data)):
        if data[t] // 2 == host:
            obs = data[t] % 2
            outcomes.append(obs)
            for p in {p // 2: p for p in data[max(0, t-window):t]}.values():
                after.setdefault(p, []).append(obs)
            if len(outcomes) == labels:
                return outcomes, after, t
    return outcomes, after, None


def rebuild(data, item, rule, labels):
    actions, reach = 2*item["drawers"], rule.split(":")[2]
    window = max(1, actions//int(reach[2:])) if reach.startswith("A/") else int(reach)
    outcomes, after, at = look(data, item["host"], item["born"], labels, window)
    found = dict(looked=at, watched=len(outcomes), trained=0)
    if at is not None:
        found["trained"] = data.count(2*item["host"], at+1) + data.count(2*item["host"]+1, at+1)
        found["selected"] = [a for a in range(actions) if judge(
            rule, actions, outcomes, after.get(2*a, []), after.get(2*a+1, []))[0]]
    return found


def check(folder):
    stream = json.loads((folder / "stream.json").read_text())["result"]
    if stream["command"][:2] != [generator, "--generate"]:
        raise ValueError(f"MISMATCH {folder} program")
    data = subprocess.check_output(stream["command"])
    if hashlib.sha256(data).hexdigest() != stream["sha256"]:
        raise ValueError(f"MISMATCH {folder} stream")
    known, count = {}, 0
    for path in sorted(folder.glob("*.json")):
        record = json.loads(path.read_text())
        words = dict(w.split("=", 1) for w in record.get("command", []) if "=" in w)
        if not words.get("update", "").startswith("squares"):
            continue
        # A failed run saw no pull after its last completed one.
        end = record["result"]["failed"]
        seen = data if end is None else data[:end+1]
        for item in record["result"]["items"]:
            key = item["host"], item["born"], words["group"], int(words["look"]), end
            if key not in known:
                known[key] = rebuild(seen, dict(item, drawers=int(stream["command"][2])), *key[2:4])
            if {k: item.get(k) for k in known[key]} != known[key]:
                raise ValueError(f"MISMATCH {path} item {key[:2]}")
            count += 1
    return folder.name, count


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=["pilot", "report"], default="report")
    parser.add_argument("--drawers", type=int, choices=[16, 64], action="append")
    args = parser.parse_args()
    folders = [p for n in args.drawers or [16, 64] for p in sorted((root / args.phase).glob(f"{n}-*"))]
    if not folders:
        raise ValueError("MISMATCH no records")
    with ProcessPoolExecutor(max_workers=2) as pool:
        for name, count in pool.map(check, folders):
            if not count:
                raise ValueError(f"MISMATCH {name} has no items")
            print(name, count, "items agree", flush=True)
