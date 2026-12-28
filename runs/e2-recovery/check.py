"""Check the learned recovery records against their streams. By default no learner
runs: rebuild the switch from watching to learning straight from its definition and
compare every selected action, example count and update count of the `learned` and
`delayed` arms. With --replay rerun every recorded recovery command instead and compare
the results without times or heap.

Reads the fixed records beside this file, runs their recorded commands and writes
nothing. No path arguments.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import runpy
import subprocess

root = Path("runs/e2-recovery")
window, floor = 16, 24


def watch(pairs, stop, host):
    """Examples and openings by action then outcome, for the host's labels up to stop."""
    seen, opened = [0]*256, [0]*256
    labels = successes = 0
    for t in range(1, stop+1):
        if pairs[t] // 2 != host:
            continue
        obs = pairs[t] % 2
        labels += 1
        successes += obs
        latest = {}
        for p in pairs[max(0, t-window):t]:
            latest[p // 2] = p
        for p in latest.values():
            seen[p] += 1
            opened[p] += obs
    return seen, opened, labels, successes


def select(seen, opened, labels, successes, threshold):
    def deviation(p):
        return abs(Fraction(opened[p], seen[p]) - Fraction(successes, labels))
    return [a for a in range(len(seen) // 2) if min(seen[2*a], seen[2*a+1]) >= floor
            and (deviation(2*a) + deviation(2*a+1)) / 2 > threshold]


def updates(pairs, start, masks):
    """Labels after the boundary, by whether the pull before was a selected one."""
    counts = {h: [0, 0] for h in masks}
    for t in range(start+1, len(pairs)):
        host = pairs[t] // 2
        if host in masks:
            counts[host][pairs[t-1] // 2 in masks[host]] += 1
    return counts


def compare(pairs, record):
    result = record["result"]
    delay, threshold = int(record["command"][5]), Fraction(record["command"][6])
    start = (len(pairs)-1) // delay
    masks, wrong = {}, []

    def expect(label, found, value):
        if found != value:
            wrong.append(label)

    for item in result["items"]:
        host, mask = item["host"], item["true"]
        if threshold:
            seen, opened, labels, successes = watch(pairs, start, host)
            mask = select(seen, opened, labels, successes, threshold)
            expect(f"{host} support", item["support"], seen[:len(item["support"])])
            expect(f"{host} prefix", item["prefix_labels"], labels)
        expect(f"{host} selected", item["selected"], mask)
        masks[host] = set(mask)
    counts = updates(pairs, start, masks)
    for item in result["items"]:
        expect(f"{item['host']} updates", item["labels"], counts[item["host"]][0])
    block, = result["blocks"]
    for kind in ("convention", "sticking"):
        for i, name in enumerate(("idle", "touch")):
            total = sum(counts[v["host"]][i] for v in result["items"] if v["kind"] == kind)
            for field in ("offered", "used"):
                expect(f"{kind} {name} {field}", block[kind][name][field], total)
    expect("item updates", result["source_updates"], sum(map(sum, counts.values())))
    expect("head updates", result["head_updates"], len(pairs)-1)
    if wrong:
        raise ValueError("MISMATCH " + ", ".join(wrong))


def stream(folder):
    record = json.loads((folder / "stream.json").read_text())["result"]
    pairs = subprocess.check_output(record["command"])
    if hashlib.sha256(pairs).hexdigest() != record["sha256"]:
        raise ValueError(f"MISMATCH {folder} stream")
    return pairs


def replay():
    checksum = runpy.run_path("runs/e2/study.py")["checksum"]

    def run(path):
        record = json.loads(path.read_text())
        result = json.loads(subprocess.check_output(record["command"], input=pairs))
        print(path, result["processor_seconds"], flush=True)
        return checksum(result) != record["checksum"]

    count, wrong = 0, []
    for folder in sorted(root.glob("[cr]*/2*")):
        pairs = stream(folder)
        paths = [p for p in sorted(folder.glob("*.json")) if p.name != "stream.json"
                 and "e2_recovery" in json.loads(p.read_text())["command"][0]]
        with ThreadPoolExecutor(max_workers=2) as pool:
            wrong += [str(p) for p, bad in zip(paths, pool.map(run, paths)) if bad]
        count += len(paths)
    if wrong or not count:
        raise ValueError("MISMATCH replay " + ", ".join(wrong))
    print(count, "recorded runs repeat")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--replay", action="store_true")
    if parser.parse_args().replay:
        replay()
    else:
        for seed in json.loads((root / "settings.json").read_text())["report"]:
            folder = root / "report" / str(seed)
            data = stream(folder)
            for arm in ("learned", "delayed"):
                compare(data, json.loads((folder / f"{arm}.json").read_text()))
                print(seed, arm, "agrees", flush=True)
