"""Check the learned recovery records against their streams. By default no learner
runs: rebuild the switch from watching to learning straight from its definition and
compare every selected action, example count and update count of the `learned` and
`delayed` arms. With --replay rerun every recorded recovery command instead and compare
the results without times or heap.

Reads the fixed records beside this file and writes nothing. No path arguments. Runs
only the generator and learner commands that the settings and the committed choice
give, and refuses a record that names another one.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import runpy
import subprocess

study = runpy.run_path("runs/e2-recovery/study.py")
root, settings, model = (study[k] for k in ("root", "settings", "model"))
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
            expect(f"{host} support", item["support"], seen)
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


def commands(phase, seed):
    """The learner commands behind one recorded seed, by file name."""
    choice = json.loads((root / "selection.json").read_text())
    if phase == "report":
        jobs = study["comparisons"](seed, choice)
    else:
        jobs = dict(plain=model())
        jobs.update({f"fit-{c}-{int(p)}": model("squares", c, p)
                     for c in settings["c"] for p in settings["project"]})
        jobs.update({f"constant-{a}": model("constant", a) for a in settings["constant"]})
        jobs.update({f"group-{d}-{t}": model("squares", *choice["fit"]["parameters"],
                                             delay=d, threshold=t)
                     for d in settings["prefix_denominator"] for t in settings["threshold"]})
    return {k: v for k, v in jobs.items() if v[0] == study["exe"]}


def load(path, command):
    record = json.loads(path.read_text())
    if record.get("command", record["result"].get("command")) != command:
        raise ValueError(f"MISMATCH {path} command")
    return record


def stream(phase, seed):
    folder = root / phase / str(seed)
    command = [study["e2"]["exe"], "--generate", "64", "4", str(seed), str(study["steps"])]
    record = load(folder / "stream.json", command)["result"]
    pairs = subprocess.check_output(command)
    if hashlib.sha256(pairs).hexdigest() != record["sha256"]:
        raise ValueError(f"MISMATCH {folder} stream")
    return pairs


def replay():
    def run(job):
        path, command = job
        record = load(path, command)
        result = json.loads(subprocess.check_output(command, input=pairs))
        print(path, result["processor_seconds"], flush=True)
        return study["e2"]["checksum"](result) != record["checksum"]

    count, wrong = 0, []
    for phase in ("choose", "report"):
        for seed in settings[phase]:
            pairs = stream(phase, seed)
            jobs = [(root / phase / str(seed) / f"{name}.json", command)
                    for name, command in commands(phase, seed).items()]
            with ThreadPoolExecutor(max_workers=2) as pool:
                wrong += [str(p) for (p, _), bad in zip(jobs, pool.map(run, jobs)) if bad]
            count += len(jobs)
    if wrong:
        raise ValueError("MISMATCH replay " + ", ".join(wrong))
    print(count, "recorded runs repeat")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--replay", action="store_true")
    if parser.parse_args().replay:
        replay()
    else:
        for seed in settings["report"]:
            data = stream("report", seed)
            for arm in ("learned", "delayed"):
                path = root / "report" / str(seed) / f"{arm}.json"
                compare(data, load(path, commands("report", seed)[arm]))
                print(seed, arm, "agrees", flush=True)
