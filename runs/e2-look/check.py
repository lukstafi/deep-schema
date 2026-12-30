"""Check the records and tables in runs/e2-look without look.py, tables.py or replay.py.

Make each stream again and compare its digest. Compute every column of lengths.csv, seeds.csv and
causes.csv, and most of items.csv, from the saved blocks, events and items, for the most
part with the functions of runs/e2-fresh/check.py. Rebuild every item's look from the stream with
runs/e2-found/check.py. The found arms must agree until the smaller limit first turns an item
away. At 256 drawers no found arm may be there unless the handed items arrive on most streams.
Compute heads.csv from the blocks, and what a head's step alone leaves with one number for every
weight and moments that add up every gap between pulls.

For gaps.csv and the columns of items.csv on its learning, learn every item again with `jumped`,
which goes pull by pull inside the windows and from event to event elsewhere. Hold that against
`plainly`, one plain step per pull, for every item at 16 drawers and for the first of each arm at
64. At 256 a plain pass takes over a minute an item and is left out.

The learner's errors in each block, its requests and refusals, and the machine's time, speed and
memory exist only in what it printed, and here the tables are only held against that.

Reads fixed records and writes nothing. Runs only the generator built in this checkout.
"""
from array import array
from bisect import bisect_left
from concurrent.futures import ProcessPoolExecutor
import csv
from fractions import Fraction
import hashlib
import json
from math import isclose
from pathlib import Path
import runpy
import subprocess
import sys

root, trial, big = Path("runs/e2-look"), Path("runs/e2-fresh/trial"), 256
fresh = runpy.run_path("runs/e2-fresh/check.py")
rebuild = runpy.run_path("runs/e2-found/check.py")["rebuild"]
cause, kinds, limits, arrives, doubling, generator = (fresh[k] for k in ("cause", "kinds", "limits", "arrives", "doubling", "generator"))
arms, block, seeds = ("oracle", "supplied", "found-half", "found-wide"), 10000, (20031, 20032, 20033)
bins = ("to N/4", "to N/2", "to N", "to 2N", "to 4N", "over 4N")


# Every column that seeds.csv must have. The other tables are read by name as well.
seed_columns = """drawers seed arm T fine D below second_half convention sticking coin head_weights head_reserved
head_auxiliary source_weights source_reserved source_auxiliary test_initial test_weights head_updates source_updates
test_fits processor_seconds steps_per_second peak_heap_bytes items coin_items convention_copies convention_covered
sticking_copies sticking_covered missed not_ready all_covered_at all_ready_at admission_steps first_admission
last_admission pulls_missed pulls_added""".split()


class Pulls(array):
    """A stream as numbers, which counts a pair between two steps as bytes do."""
    def index(self):
        self.where = [array("I") for _ in range(1024)]
        for t, p in enumerate(self):
            self.where[p].append(t)

    def count(self, pair, low=0, high=None):
        at = self.where[pair]
        return (len(at) if high is None else bisect_left(at, high)) - bisect_left(at, low)


def pins():
    lines = (line.split("#")[0] for line in Path("reference/expected.txt").read_text().splitlines())
    rows = dict(map(str.strip, line.split("=", 1)) for line in lines if "=" in line)
    return {n: Fraction(rows[f"workshop.threshold.{n}.pinned"]) for n in (16, 64, big)}


def words(n, arm):
    """The command of an arm. At 256 drawers it is written from the look's description: the learner
    of the fresh series at 64 with the limit and threshold of 256."""
    own = json.loads(Path("runs/e2-fresh/settings.json").read_text())["commands"][str(min(n, 64))][arm].split()
    if n < big:
        return own
    pin = pins()[big]
    return [*own[:2], str({"found-wide": 512}.get(arm, 128)), *own[3:6], f"{pin.numerator}/{pin.denominator}", *own[7:]]


def present(n):
    """The arms that must be there. Found items ran at 256 only if the handed ones arrive."""
    if n < big:
        return arms
    times = [json.loads((root / str(seed) / "supplied.json").read_text())["result"]["T"] for seed in seeds]
    return arms if sum(t is not None for t in times) >= 2 else arms[:2]


def load(n, seed):
    folder = root / str(seed) if n == big else trial / f"{n}-{seed}"
    names = {p.name for p in folder.iterdir()}
    if n == big and names != {"stream.json", *(f"{a}.json" for a in present(n))}:
        raise ValueError(f"MISMATCH files of {folder}")
    return {name: json.loads((folder / f"{name}.json").read_text()) for name in ("stream", *present(n))}


def stream(n, seed, saved):
    command = [generator, "--generate", str(n), "4", str(seed), str(4*65536*n if n == big else 65536*n)]
    data = subprocess.check_output(command)
    if saved["command"] != command or saved["sha256"] != hashlib.sha256(data).hexdigest():
        raise ValueError(f"MISMATCH stream {n}-{seed}")
    out = Pulls("H" if n == big else "B", data)
    if sys.byteorder != "little" and n == big:
        out.byteswap()
    out.index()
    return out, hashlib.md5(data).hexdigest()


def shown(n, arm, r, end, pin):
    """The row of lengths.csv: only blocks, admissions and looks that ended by this length."""
    blocks = [b for b in r["blocks"] if b[0] + block <= end]
    last, of = doubling(blocks)[-1], kinds(n)
    out = dict(T=arrives(doubling(blocks), pin), fine=arrives(blocks, pin), check=last[0], D=last[1], below=int(last[1] < pin))
    for k in ("convention", "sticking", "coin"):
        own = [d for d, kind in zip(last[6], of, strict=True) if kind == k]
        out[k] = sum(own)/len(own)
    return {**out, **(counted(n, r, end) if arm in limits else {})}


def counted(n, r, end):
    of, first, ready, coins = kinds(n), {}, {}, 0
    items = [v for v in sorted(r["items"], key=lambda v: v["born"]) if v["born"] <= end]
    for v in items:
        part = cause(n, v["host"])
        coins += part is None
        if part is not None:
            first.setdefault(part, []).append(v["born"])
            if v["looked"] is not None and v["looked"] <= end:
                ready.setdefault(part, []).append(v["looked"])
    causes, born = n//8 + n//4, {v["born"] for v in items} - {0}
    out = dict(items=len(items), coin_items=coins, missed=causes - len(first), not_ready=causes - len(ready),
               all_covered_at=max(map(min, first.values())) if len(first) == causes else None,
               all_ready_at=max(map(min, ready.values())) if len(ready) == causes else None,
               admission_steps=len(born), first_admission=min(born, default=None), last_admission=max(born, default=None))
    for k in ("convention", "sticking"):
        own = [v for p, v in first.items() if of[p] == k]
        out.update({f"{k}_covered": len(own), f"{k}_copies": sum(map(len, own)) - len(own)})
    return out


def plainly(n, data, v, ends):
    """One item, one pull at a time. The rows of its windows by bin and the labels of its lines."""
    own = {p: [.5, 0., 0] for a in v["selected"] for p in (2*a, 2*a + 1)}
    of = [cause(n, a) == cause(n, v["host"]) for a in range(2*n)]
    pooled, host, sticks = [.5, 0.], v["host"], v["host"] >= n
    p11, p12, p22, y, x = 10., 0., 10., .5, .5
    truth = 1. if sticks else .5
    since, windows, had = 0, [[[0, 0., 0., 0.] for _ in bins] for _ in ends], []
    # The exact belief needs a start before the look. Forty lives of a cause are enough.
    start = max(0, v["looked"] - 40*4*n)
    before = data[start-1] if start else data[0]
    for t in range(start, len(data)):
        pair = data[t]
        action, obs = pair >> 1, pair & 1
        if of[action]:
            truth = 0. if sticks else float((obs == 1) == ((action ^ action >> 1 ^ host ^ host >> 1) & 1 == 0))
            since = 0
        truth += (1 - truth)/n if sticks else .16/n*(1 - 2*truth)
        since += 1
        if t > v["looked"]:
            if action == host:
                line = own.get(before)
                if line:
                    line[2] += 1
                    step = .1/(1 + line[2]/1000)*(obs - line[0] - line[1]*x)
                    line[0], line[1] = line[0] + step, line[1] + step*x
                else:
                    g1, g2 = p11 + p12*x, p12 + p22*x
                    s = 1 + g1 + g2*x
                    miss = (obs - pooled[0] - pooled[1]*x)/s
                    pooled = [pooled[0] + g1*miss, pooled[1] + g2*miss]
                    p11, p12, p22 = p11 - g1*g1/s, p12 - g1*g2/s, p22 - g2*g2/s
            line = own.get(pair, pooled)
            x, y = y, min(1., max(0., line[0] + line[1]*y))
        for i, end in enumerate(ends):
            if end - 512*n < t <= end:
                j = 0 if 4*since <= n else 1 if 2*since <= n else 2 if since <= n else 3 if since <= 2*n else 4 if since <= 4*n else 5
                row = windows[i][j]
                row[0] += 1
                row[1] += (y - truth)**2
                row[2] += y
                row[3] += truth
            if t == end:
                had.append([w[2] for w in own.values()] if t >= v["looked"] else None)
        before = pair
    # Why 256 drawers need more room is at the head of replay.py.
    if not all(isclose(a, b, rel_tol=0, abs_tol=1e-5 if n == big else 1e-8) for a, b in zip(pooled, v["line"], strict=True)):
        raise ValueError(f"MISMATCH line of {host}")
    return windows, had


def views(n, data, host, ends):
    """For each window the bin of the time since the last pull of the cause and the exact belief,
    step by step, from powers of the chance that nothing changed."""
    sticks, out = host >= n, []
    at = sorted((t, p) for a in range(2*n) if cause(n, a) == cause(n, host) for p in (2*a, 2*a + 1) for t in data.where[p])
    names = [0 if 4*g <= n else 1 if 2*g <= n else 2 if g <= n else 3 if g <= 2*n else 4 if g <= 4*n else 5 for g in range(100*n)]
    for end in ends:
        low, view = end - 512*n + 1, []
        i = bisect_left(at, (low + 1,)) - 1
        while len(view) < 512*n:
            t, pair = at[i]
            until = min(at[i+1][0] if i + 1 < len(at) else end + 1, end + 1)
            action, obs = pair >> 1, pair & 1
            same = (obs == 1) == ((action ^ action >> 1 ^ host ^ host >> 1) & 1 == 0)
            for g in range(max(t, low) - t + 1, until - t + 1):
                view.append((names[g], 1 - (1 - 1/n)**g if sticks else .5 + (.5 if same else -.5)*(1 - .32/n)**g))
            i += 1
        out.append(view)
    return out


def jumped(n, data, v, ends):
    """What plainly gives, faster: outside the windows it goes from one pull of the item's own or
    chosen handles to the next. In between the shared line alone moves the answer."""
    own = {p: [.5, 0., 0] for a in v["selected"] for p in (2*a, 2*a + 1)}
    pooled, host = [.5, 0.], v["host"]
    p11, p12, p22, y, x, at = 10., 0., 10., .5, .5, v["looked"]
    view = views(n, data, host, ends)
    windows, had = [[[0, 0., 0., 0.] for _ in bins] for _ in ends], []

    def move(steps):
        """That many steps of the shared line, none of them in a window."""
        nonlocal x, y
        c, m = pooled
        if steps > 1 and 0 < m < 1:
            # With a slope between zero and one the answer goes one way, so only its end can be cut.
            level = c/(1 - m)
            x, y = (min(1., max(0., level + m**k*(y - level))) for k in (steps - 1, steps))
        else:
            for _ in range(steps):
                x, y = y, min(1., max(0., c + m*y))

    def note(i, t):
        j, truth = view[i][t - ends[i] + 512*n - 1]
        row = windows[i][j]
        row[0] += 1
        row[1] += (y - truth)**2
        row[2] += y
        row[3] += truth

    def until(stop):
        """Bring the answer to this step by the shared line."""
        nonlocal x, y, at
        for i, end in enumerate(ends):
            low = end - 512*n + 1
            if at < end and stop >= low:
                if at < low - 1:
                    move(low - 1 - at)
                    at = low - 1
                c, m = pooled
                for t in range(at + 1, min(stop, end) + 1):
                    x, y = y, min(1., max(0., c + m*y))
                    note(i, t)
                at = min(stop, end)
        move(stop - at)
        at = stop

    marks = sorted(t for p in {2*host, 2*host + 1, *own} for t in data.where[p][bisect_left(data.where[p], at + 1):])
    for t in [*marks, len(data)]:
        while len(had) < len(ends) and ends[len(had)] < t:
            had.append([w[2] for w in own.values()] if ends[len(had)] >= v["looked"] else None)
        until(t - 1)
        if t == len(data):
            break
        pair = data[t]
        if pair >> 1 == host:
            obs, line = pair & 1, own.get(data[t-1])
            if line:
                line[2] += 1
                step = .1/(1 + line[2]/1000)*(obs - line[0] - line[1]*x)
                line[0], line[1] = line[0] + step, line[1] + step*x
            else:
                g1, g2 = p11 + p12*x, p12 + p22*x
                s = 1 + g1 + g2*x
                miss = (obs - pooled[0] - pooled[1]*x)/s
                pooled = [pooled[0] + g1*miss, pooled[1] + g2*miss]
                p11, p12, p22 = p11 - g1*g1/s, p12 - g1*g2/s, p22 - g2*g2/s
        line = own.get(pair, pooled)
        x, y, at = y, min(1., max(0., line[0] + line[1]*y)), t
        for i, end in enumerate(ends):
            if end - 512*n < t <= end:
                note(i, t)
    if not all(isclose(a, b, rel_tol=0, abs_tol=1e-5 if n == big else 1e-8) for a, b in zip(pooled, v["line"], strict=True)):
        raise ValueError(f"MISMATCH line of {host}")
    return windows, had


def close(value, text, room=1e-6):
    """A figure of a table against the same one worked out again."""
    return isclose(float(text), value, rel_tol=room, abs_tol=1e-9)


def binned(n, arm, runs, ends, made, table):
    """Compare rows of gaps.csv with items learned again, all of an arm at once. At 256 drawers
    rounding alone moves a single item's error by a few percent and a mean over a bin by 0.2."""
    room = .01 if n == big else 1e-6
    for i, end in enumerate(ends):
        for k in ("convention", "sticking"):
            own = [made[v["host"]][0][i] for v in runs[arm]["items"]
                   if kinds(n)[cause(n, v["host"])] == k and v["looked"] is not None and v["looked"] < end - 512*n + 1]
            for j, name in enumerate(bins):
                steps, *sums = (sum(w[j][m] for w in own) for m in range(4))
                if not steps:
                    continue
                row = table.pop((arm, str(end), k, name))
                if (int(row["items"]), int(row["steps"])) != (len(own), steps) or not all(
                        close(s/steps, row[c], m) for s, c, m in zip(sums, ("error", "answer", "belief"), (room, room, 1e-6))):
                    raise ValueError(f"MISMATCH gaps of {arm} at {n}, {end}, {k}, {name}")


def examples(n, data, v):
    """The fewest examples of an outcome of a pull that matters, looking back from each label of the
    item's watch."""
    matter = {a for a in range(2*n) if cause(n, a) == cause(n, v["host"])}
    counts, host = dict.fromkeys((p for a in matter for p in (2*a, 2*a + 1)), 0), v["host"]
    for t in (t for p in (2*host, 2*host + 1) for t in data.where[p] if v["born"] < t <= v["looked"]):
        seen = set()
        for pair in reversed(data[max(0, t - n//4):t]):
            if pair >> 1 in matter and pair >> 1 not in seen:
                seen.add(pair >> 1)
                counts[pair] += 1
    return min(counts.values())


def same(n, one, other):
    """Hold the two ways to learn an item against each other."""
    if one[1] != other[1] or any(a[0] != b[0] or not all(isclose(x, y, rel_tol=1e-6, abs_tol=1e-9) for x, y in zip(a, b))
                                 for v, w in zip(one[0], other[0], strict=True) for a, b in zip(v, w, strict=True)):
        raise ValueError(f"MISMATCH jumps at {n}")


def rows(name, n, seed, *keys):
    with open(root / f"{name}.csv", newline="") as f:
        own = [r for r in csv.DictReader(f) if (r["drawers"], r["seed"]) == (str(n), str(seed))]
    out = {tuple(r[k] for k in keys): r for r in own}
    if len(out) != len(own):
        raise ValueError(f"MISMATCH {name} has a row twice")
    return out


def compare(row, own, where, unread=()):
    fresh["compare"]({k: v for k, v in row.items() if k not in ("pulls", *unread)}, own, where)


def one(job):
    """Everything about one stream."""
    n, seed = job
    records, pin, ends = load(n, seed), pins()[n], [65536*n*k for k in ((1, 2, 4) if n == big else (1,))]
    data, md5 = stream(n, seed, records["stream"])
    runs = {arm: records[arm]["result"] for arm in present(n)}
    programs = {r["program"] for r in records.values()}
    if len(programs) != 1:
        raise ValueError("MISMATCH programs")
    table, gaps = rows("lengths", n, seed, "arm", "pulls"), rows("gaps", n, seed, "arm", "pulls", "kind", "since")
    for arm, r in runs.items():
        if records[arm]["sha256"] != records["stream"]["sha256"] or r["stream_digest"] != md5 or r["failed"] is not None:
            raise ValueError(f"MISMATCH run of {arm} on {n}-{seed}")
        if records[arm]["command"] != [generator, str(n), "4", str(seed), str(ends[-1]), *words(n, arm)]:
            raise ValueError(f"MISMATCH command of {arm} at {n}")
        for end in ends:
            compare(table.pop((arm, str(end))), shown(n, arm, r, end, pin), f"{arm} on {seed} at {end}")
    if "found-wide" in runs:
        fresh["cut_short"](runs["found-half"], runs["found-wide"], n//2)
    kept(n, seed, runs, data, ends, gaps)
    if n == big:
        largest(seed, runs, data, pin, ends)
    if table or gaps:
        raise ValueError("MISMATCH rows of no run")
    return n, seed, programs.pop(), sum(len(r.get("items", [])) for r in runs.values())


def kept(n, seed, runs, data, ends, gaps):
    """Every look, item and cause, and what items.csv and gaps.csv say of their learning."""
    items, looks, made, count = rows("items", n, seed, "arm", "host"), {}, {}, 0
    for arm in runs.keys() & limits.keys():
        for v in runs[arm]["items"]:
            key = v["host"], v["born"]
            if key not in looks:
                looks[key] = rebuild(data, dict(v, drawers=n), "evidence:0.001:A/8", 1024)
            if {k: v.get(k) for k in looks[key]} != looks[key]:
                raise ValueError(f"MISMATCH look of {key} in {arm}")
        expected, _ = fresh["listed"](n, runs[arm])
        for v in runs[arm]["items"]:
            row, key = items[arm, str(v["host"])], (v["host"], v["born"])
            extra = dict(waited=sum(data.count(2*v["host"] + bit, 1, v["born"] + 1) for bit in (0, 1)))
            if v["looked"] is not None:
                if key not in made:
                    made[key] = jumped(n, data, v, ends), examples(n, data, v)
                    if n == 16 or n == 64 and v is runs[arm]["items"][0]:
                        same(n, made[key][0], plainly(n, data, v, ends))
                (windows, had), fewest = made[key]
                extra.update(watched_fewest=fewest, own_fewest=min(had[-1]), own_fewest_usual=had[0] and min(had[0]))
                whole = v["looked"] < ends[-1] - 512*n + 1
                error = sum(w[1] for w in windows[-1])/(512*n)
                if (row["window_error"] != "") != whole or whole and not close(error, row["window_error"], .1 if n == big else 1e-6):
                    raise ValueError(f"MISMATCH error of item {v['host']} in {arm}")
            compare(row, {**expected[v["host"]], **extra}, f"item {v['host']} in {arm}", ("window_error",))
            count += 1
        if arm != "found-half":
            binned(n, arm, runs, ends, {v["host"]: made[v["host"], v["born"]][0] for v in runs[arm]["items"] if v["looked"] is not None}, gaps)
    if count != len(items):
        raise ValueError("MISMATCH rows of no item")


def largest(seed, runs, data, pin, ends):
    """What only the runs at 256 drawers have: their costs and causes."""
    n, by_seed, causes = big, rows("seeds", big, seed, "arm"), rows("causes", big, seed, "arm", "part")
    for arm, r in runs.items():
        own = fresh["read"](n, arm, r, pin, data)
        if arm in limits:
            own.update(counted(n, r, ends[-1]))
            for part, cell in fresh["listed"](n, r)[1].items():
                compare(causes.pop((arm, str(part))), cell, f"cause {part} in {arm}", ("part",))
        row = by_seed.pop((arm,))
        if [*row] != seed_columns:
            raise ValueError("MISMATCH columns of seeds.csv")
        # The counts that only the fresh series tabulates are left out here.
        compare(row, {k: v for k, v in own.items() if k in seed_columns}, f"{arm} on {seed}")
    if by_seed or causes:
        raise ValueError("MISMATCH rows of no run")


def alone(n, kind, labels):
    """The mean of a head's update from exact beliefs, with one number for every weight. A gap of k
    steps between two pulls of a cause has the chance p(1-p)^k, and the world moves once more."""
    def average(f, p):
        return sum(p*(1 - p)**k*f(k + 1) for k in range(200*n))
    level = average(lambda g: 1 - (1 - 1/n)**g, 1/n)
    refill = average(lambda g: (1 - (1 - 1/n)**g)**2, 1/n) - level**2
    bit = average(lambda g: (.5*(1 - 2*.16/n)**g)**2, 4/n)
    of = [k for k in kinds(n) if k != "coin"]
    mean = [1.] + [.5 if k == "convention" else level for k in of]
    spread = [0.] + [bit if k == "convention" else refill for k in of]
    length = sum(m*m + v for m, v in zip(mean, spread))
    weights, target = [.5] + [0.]*len(of), [0.] + [0.]*len(of)
    target[1 + of.index(kind)] = 1.
    out = {}
    for k in range(1, max(labels) + 1):
        miss = [t - w for t, w in zip(target, weights)]
        off = sum(m*d for m, d in zip(mean, miss))
        rate = 100/(1000 + k)/length
        weights = [w + rate*(m*off + v*d) for w, m, v, d in zip(weights, mean, spread, miss)]
        if k in labels:
            miss = [t - w for t, w in zip(target, weights)]
            out[k] = sum(m*d for m, d in zip(mean, miss))**2 + sum(v*d*d for v, d in zip(spread, miss))
    return out


def heads():
    """heads.csv from the saved blocks and a head's step."""
    with open(root / "heads.csv", newline="") as f:
        saved = [*csv.DictReader(f)]
    table = {(int(r["drawers"]), r["kind"], int(r["check"])): r for r in saved}
    if len(table) != len(saved):
        raise ValueError("MISMATCH heads.csv has a row twice")
    for n in (16, 64, big):
        folders = [root / str(seed) if n == big else trial / f"{n}-{seed}" for seed in seeds]
        blocks = {arm: [{b[0]: b[6] for b in json.loads((p / f"{arm}.json").read_text())["result"]["blocks"]} for p in folders] for arm in arms[:2]}
        last = max(b for b in blocks["oracle"][0] if b % 1000 == 0 and (b//1000).bit_count() == 1)
        checks = [last >> k for k in range(5)]
        for kind in ("convention", "sticking"):
            step = alone(n, kind, [at//(2*n) for at in checks])
            for at in checks:
                row, own = table.pop((n, kind, at)), dict(labels=at//(2*n), step_alone=step[at//(2*n)])
                for arm, name in (("oracle", "exact_beliefs"), ("supplied", "handed_items")):
                    errors = [d for b in blocks[arm] for d, k in zip(b[at], kinds(n), strict=True) if k == kind]
                    own[name] = sum(errors)/len(errors)
                if not all(isclose(float(row[k]), v, rel_tol=1e-9) for k, v in own.items()):
                    raise ValueError(f"MISMATCH heads at {n}, {kind}, {at}")
    if table:
        raise ValueError("MISMATCH rows of heads.csv")
    print("heads agree", flush=True)


def within(jobs):
    """Each table has rows for exactly the streams it is about. seeds.csv and causes.csv are about
    256 drawers alone."""
    for name in ("lengths", "seeds", "items", "causes", "gaps"):
        of = {(n, seed) for n, seed in jobs if n == big or name not in ("seeds", "causes")}
        with open(root / f"{name}.csv", newline="") as f:
            if {(int(r["drawers"]), int(r["seed"])) for r in csv.DictReader(f)} != of:
                raise ValueError(f"MISMATCH streams of {name}")


def main():
    jobs, programs = [(n, seed) for n in (big, 64, 16) for seed in seeds], {}
    within(jobs)
    heads()
    with ProcessPoolExecutor(max_workers=3) as pool:
        for n, seed, program, items in pool.map(one, jobs):
            programs.setdefault(n == big, set()).add(program)
            print(n, seed, items, "items and all rows agree", flush=True)
    if len(programs[True]) != 1:
        raise ValueError("MISMATCH programs")
    print("program", *programs[True], flush=True)


if __name__ == "__main__":
    main()
