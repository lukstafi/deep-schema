"""Check the records, tables and verdict in runs/e2-wait without study.py or tables.py.

Make each stream again and compare its digests. Hold every command, checksum and digest against the
records. Rebuild from the stream which handles still waited at every 512th label, with their steps
and labels, and compare that with what the learner followed. If such a handle got its item before
its next label, the share that was followed must be the score of that admission, which another part
of the program saved. Then compute the tables and the verdict again. `waiting` must repeat the items of its record in runs/e2-search.

What the learners answered has no second learner here. Hand checks of the inputs are in
test/test_growth.ml.

Reads fixed records and writes nothing. Runs only the generator built in this checkout.
"""
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import csv
import hashlib
import json
from pathlib import Path
import runpy
from statistics import mean, median
import struct
import subprocess

root, recorded, exe = Path("runs/e2-wait"), Path("runs/e2-search"), "_build/default/bin/e2.exe"
digest, volatile = (runpy.run_path("runs/e2-256/check.py")[k] for k in ("digest", "volatile"))
sizes, seeds = (64, 256), (20031, 20032, 20033)
short = {64: 1048576, 256: 4194304}
arms = {"waiting": 7340032, "constant": short[256], "sign": 7340032, "own": 7340032, "own-constant": short[256]}


def need(yes, what):
    if not yes:
        raise ValueError(f"MISMATCH {what}")


def pulls(n, arm):
    return short[64] if n == 64 else arms[arm]


def same(a, text):
    return text == "" if a is None else abs(a - float(text)) <= 1e-9*max(1, abs(a))


def record(n, seed, arm, sha, md5):
    own = json.loads((root / f"{n}-{seed}" / f"{arm}.json").read_text())
    old = json.loads((recorded / f"{n}-{seed}" / "first-half-waiting.json").read_text())
    command, end = list(old["command"]), pulls(n, arm)
    command[4] = str(end)
    command += ([] if arm == "waiting" else [f"test={arm}"]) + ["follow=512"]
    need(own["command"] == command, f"command of {n}-{seed} {arm}")
    need(own["inputs"] == digest([own["program"], command, sha]), f"inputs of {n}-{seed} {arm}")
    need(own["checksum"] == digest({k: v for k, v in own["result"].items() if k not in volatile[2:]}), f"checksum of {n}-{seed} {arm}")
    r = own["result"]
    need((own["sha256"], r["stream_digest"], r["head_updates"], r["failed"]) == (sha, md5, end, None), f"stream or end of {n}-{seed} {arm}")
    if arm == "waiting":
        need(r["growth"]["events"] == [e for e in old["result"]["growth"]["events"] if e[0] <= end], f"recorded items of {n}-{seed}")
    return own["program"], r


def one(key):
    n, seed = key
    whole = 65536*n*(4 if n == 256 else 1)
    receipt = json.loads((root / f"{n}-{seed}" / "stream.json").read_text())
    kept = receipt["result"]
    make = [exe, "--generate", str(n), "4", str(seed), str(whole)]
    data = subprocess.check_output(make)
    sha = hashlib.sha256(data).hexdigest()
    need(receipt["command"] == kept["command"] == make and receipt["sha256"] == kept["sha256"] == sha, f"stream of {key}")
    need(receipt["checksum"] == digest(kept) and receipt["inputs"] == digest([receipt["program"], make, sha]), f"receipt of {key}")
    width = 2 if n == 256 else 1
    cut = {k: data[:width*(k + 1)] for k in {pulls(n, arm) for arm in arms}}
    need(kept["parts"] == {str(k): hashlib.sha256(v).hexdigest() for k, v in cut.items()}, f"parts of {key}")
    del data
    pairs = struct.unpack(f"<{max(cut) + 1}{'H' if n == 256 else 'B'}", cut[max(cut)])
    steps = defaultdict(list)
    for at in range(1, len(pairs)):
        steps[pairs[at]//2].append(at)
    out, programs, follows = [], {receipt["program"]}, []
    held = 0
    for arm in arms:
        program, r = record(n, seed, arm, hashlib.sha256(cut[pulls(n, arm)]).hexdigest(), hashlib.md5(cut[pulls(n, arm)]).hexdigest())
        programs.add(program)
        first, coins, copies = {}, 0, 0
        for at, host, *_ in r["growth"]["events"]:
            drawer = host//2
            cause = drawer//4 if drawer < n//2 else drawer
            coins += drawer >= 3*n//4
            copies += drawer < 3*n//4 and cause in first
            if drawer < 3*n//4:
                first.setdefault(cause, (at, host))
        stick = [first.get(d) for d in range(n//2, 3*n//4)]
        there = sorted(v for v in stick if v)
        waits = sorted(sum(1 for t in steps[host] if t <= at) for at, host in there)
        # The step of an admission still counts, since the label comes before the check.
        expected = {(steps[a][k - 1], a, k) for a in range(n, 3*n//2) for k in range(1024, len(steps[a]) + 1, 512)
                    if steps[a][k - 1] <= min(pulls(n, arm), (first.get(a//2) or (pulls(n, arm),))[0])}
        need({tuple(v[:3]) for v in r["followed"]} == expected and len(expected) == len(r["followed"]), f"followed handles of {key} {arm}")
        scores = {host: (at, score) for at, host, _, score, _ in r["growth"]["events"]}
        for at, host, labels, total, left, *_ in r["followed"]:
            # The next label of the handle, or none in the stream.
            later = steps[host][labels] if labels < len(steps[host]) else len(pairs)
            if host in scores and at <= scores[host][0] < later:
                need(abs(1 - left/total - scores[host][1]) < 1e-12, f"share of {host} at its admission, {key} {arm}")
                held += 1
        follows += [(arm, v) for v in r["followed"]]
        last = n//4 - 1
        pick = lambda own, i: own[i] if len(own) > i else None
        # The drawers are even in number, so the median lies between the two in the middle.
        half = lambda own: (own[n//8 - 1] + own[n//8])/2 if len(own) > n//8 else None
        out.append(dict(
            drawers=n, seed=seed, arm=arm, pulls=pulls(n, arm), conventions=sum(c < n//8 for c in first), sticking=len(there),
            sticking_drawers=n//4, coin_items=coins, copies=copies, convention_last=max(v[0] for c, v in first.items() if c < n//8),
            sticking_first=pick([v[0] for v in there], 0), sticking_median=half([v[0] for v in there]),
            sticking_last=pick([v[0] for v in there], last), wait_median=half(waits), wait_last=pick(waits, last),
            test_initial=2*n*({"waiting": 14*n + 2, "own": 2, "own-constant": 3}.get(arm, 14*n + 3) + 1),
            processor_seconds=r["processor_seconds"]))
        need(r["test_initial"] == out[-1]["test_initial"], f"weights of {key} {arm}")
    return out, programs, follows, held


def table(name, own):
    with (root / f"{name}.csv").open() as f:
        rows = list(csv.DictReader(f))
    need(len(rows) == len(own), f"rows of {name}.csv")
    for row, mine in zip(rows, own):
        need(list(row) == list(mine), f"columns of {name}.csv")
        for k, v in mine.items():
            need(row[k] == v if isinstance(v, str) else same(v, row[k]), f"{k} of {name}.csv, {row}")


def shares(follows):
    for n in sizes:
        for arm in arms:
            own = defaultdict(list)
            for m, name, v in follows:
                if (m, name) == (n, arm) and v[2] % 1024 == 0:
                    own[v[2]].append(v)
            for labels in sorted(own):
                part = own[labels]
                share = [(v[3] - v[4])/v[3] for v in part]
                yield dict(drawers=n, arm=arm, labels=labels, handles=len(part), share_mean=mean(share), share_median=median(share),
                           passing=sum(s >= 0.1 for s in share), age_mean=mean(v[5] for v in part), offset_mean=mean(v[6] for v in part),
                           before_mean=mean(v[3] for v in part)/512, after_mean=mean(v[4] for v in part)/512)


def limits(n):
    """The gap since the own pull is geometric. The drawer has refilled by then with the chance
    u (1 - a^gap) / (1 - a), where a is the chance that a step neither refills nor empties it."""
    u, own = 1/n, 1/(2*n)
    a = (1 - u)*(1 - 1/(2*n - 1))
    gaps = [(own*(1 - own)**(k - 1), min(1, k/n), u*(1 - a**k)/(1 - a)) for k in range(1, 200*n)]
    p, x, xx, xy = (sum(w*f(z, y) for w, z, y in gaps) for f in (lambda z, y: y, lambda z, y: z, lambda z, y: z*z, lambda z, y: z*y))
    slope = (xy - x*p)/(xx - x*x)
    # Least squares on the last outcome and the age, with no constant. The first has mean square p.
    det = p*xx - (x*p)**2
    b_age = p*(xy - x*p)/det
    return dict(drawers=n, opens=p, slope=slope, offset=-slope*x, with_constant=slope*(xy - x*p)/(p*(1 - p)), without_constant=b_age*(xy - x*p)/(p*(1 - p)))


def verdict(rows):
    late = float("inf")

    def last(n, arm):
        return [late if r["sticking_last"] is None else r["sticking_last"] for r in rows if r["drawers"] == n and r["arm"] == arm]

    def ratio(n, arm):
        a, b, c = (x/y for x, y in zip(last(n, arm), last(n, "waiting")))
        return (a*b*c)**(1/3)

    wait = {n: median(r["wait_median"] or late for r in rows if r["drawers"] == n and r["arm"] == "constant") for n in sizes}
    tests = dict(constant=ratio(64, "constant") <= 0.75 and ratio(256, "constant") <= 0.4, growth=wait[256] <= 1.5*wait[64],
                 sign=min(ratio(64, "sign"), ratio(256, "sign")) >= 0.9,
                 own=all(x >= y for n in sizes for x, y in zip(last(n, "own"), last(n, "waiting"))))
    own = json.loads((root / "verdict.json").read_text())
    need(own["tests"] == tests and own["named"] == all(tests.values()), "verdict")
    need(abs(own["growth"] - wait[256]/wait[64]) < 1e-9, "growth of the verdict")
    for arm in list(arms)[1:]:
        for n in sizes:
            mine, theirs = ratio(n, arm), own["ratios"][arm][str(n)]
            need(theirs is None if mine == late else theirs is not None and abs(mine - theirs) < 1e-9, f"ratio of {arm} at {n}")
    return tests


def main():
    keys = [(n, seed) for n in sizes for seed in seeds]
    with ProcessPoolExecutor(max_workers=3) as pool:
        parts = list(pool.map(one, keys))
    rows = [row for own, *_ in parts for row in own]
    programs = set().union(*(p for _, p, *_ in parts))
    need(len(programs) == 1, "one program for all records")
    table("seeds", rows)
    table("shares", list(shares([(key[0], arm, v) for key, (_, _, own, _) in zip(keys, parts) for arm, v in own])))
    table("limits", [limits(n) for n in sizes])
    held = {n: sum(k for (m, _), (*_, k) in zip(keys, parts) if m == n) for n in sizes}
    need(all(held.values()), "a size where no followed share stands beside a score")
    print(verdict(rows))
    print("followed shares that are the score of an admission, by drawers:", held)
    print(f"{len(rows)} records, three tables and the verdict agree, program {programs.pop()}")


if __name__ == "__main__":
    main()
