"""Check the records and tables in runs/e2-change without study.py or tables.py. No learner runs.

The world. Make each stream again and compare its digests. Before the change it must be the
usual stream of its seed. Hold the recorded places against the text of E2: kinds in the same
numbers, two of each mark in a group, no old group whole. Then work out the exact filter again
from its closed form, the pulls since the last one of a group or drawer, and from the recorded
places alone. Before and after the change the outcomes must agree with its chances, for each
kind and for the kinds that the change made. The error of the constant answer, which every
block of every run prints, must be the one that this filter gives.

The runs. Compute again from the saved blocks and items every arrival, mean error, count of
items, weights, updates and test fits, before the change and after it, then the tables, the
pairs and the verdict. Every column of a table is compared or must be blank. Rebuild every
item's look with runs/e2-found/check.py on the whole stream, also when the change falls inside
its watch.

Items that go. Replay the life of every item there ever was from the events, the removals and
the stream. Work out every look, the first and with stale=remove each later one, and from them
who had to go, when, and by whose word. The record must say the same: a removal too many, too
few or at another step is refused, and so is an item for a handle that another one spoke for.
The learner that deletes its items must equal the one that keeps them until the change. One
that removes stale items must equal the one that does not until the first of them goes.

A learner's own errors and the machine's time, speed and memory exist only in what
the run printed, so there the tables are only held against that.

In the series, settings.json must have been the same at every record's commit as it is now.
Reads the fixed records of one phase and writes nothing. The only argument is the phase. Runs
only the generator built in this checkout.
"""
import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import hashlib
import importlib.util
import json
from math import inf, isclose, log, sqrt
from pathlib import Path
import re
import runpy
from statistics import mean, median
import subprocess

spec = importlib.util.spec_from_file_location("fresh_check", "runs/e2-fresh/check.py")
fresh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fresh)
generator, block = fresh.generator, fresh.block
arrives, doubling, compare, spread = fresh.arrives, fresh.doubling, fresh.compare, fresh.spread
rebuild = runpy.run_path("runs/e2-found/check.py")["rebuild"]
# Its helpers read the folder and the limits below. Handed items are one a cause at the start
# and one for each new cause.
fresh.limits["supplied"] = lambda n: 5*n//8
root = Path("runs/e2-change")
before, after = 65536, 131072
fresh.root = root
older = dict(oracle="oracle", handed="supplied", found="found-wide", lean="found-wide", trace="trace", gru="gru")
seekers, labels, level = ("found", "lean"), 1024, .001
# The arms that remove items: start, further words and sizes, in the series and in the trial.
removing = {"found-deleted": ("deleted", "", [16, 64], [16, 64]), "found-weeded": ("kept", "stale=remove", [16, 64], [16, 64]),
            "lean-kept": ("kept", "", [16], [16, 64]), "lean-fresh": ("fresh", "", [16], [16, 64]),
            "lean-weeded": ("kept", "stale=remove", [16], [16, 64])}
timing = ("processor_seconds", "steps_per_second", "peak_heap_bytes")
classes = ("convention", "sticking_stayed", "sticking_new", "coin_stayed", "coin_new")


def layout(n, places):
    """For each drawer its class, group and mark after the change, from its place alone."""
    if sorted(places) != list(range(n)):
        raise ValueError("MISMATCH places")
    kind = ["convention"]*(n//2) + ["sticking"]*(n//4) + ["coin"]*(n//4)
    now = [kind[p] for p in places]
    groups = defaultdict(set)
    for d, p in enumerate(places):
        if (kind[d] == "convention") != (now[d] == "convention"):
            raise ValueError("MISMATCH a convention drawer changed its kind")
        if now[d] == "convention":
            groups[p//4].add(d)
    marks = {g: sorted(places[d] % 2 for d in own) for g, own in groups.items()}
    if any(v != [0, 0, 1, 1] for v in marks.values()) or len(groups) != n//8:
        raise ValueError("MISMATCH marks")
    if any(own == set(range(4*g, 4*g+4)) for own in groups.values() for g in range(n//8)):
        raise ValueError("MISMATCH an old group is whole")
    moved = Counter((kind[d], now[d]) for d in range(n) if kind[d] != "convention")
    if set(moved.values()) != {n//8} or len(moved) != 4:
        raise ValueError("MISMATCH drawers that changed places")
    if any(d != p and kind[d] == now[d] != "convention" for d, p in enumerate(places)):
        raise ValueError("MISMATCH a drawer moved within its kind")
    return [k if k == "convention" else f"{k}_{'stayed' if kind[d] == k else 'new'}" for d, k in enumerate(now)]


def filtered(n, places, data, change):
    """The constant answer's error before each pull, and how far the outcomes stray from the
    filter's chances. The error needs only the time since each last pull, so it moves on by a
    factor a step. Chances are worked out for the pulled handle alone."""
    r, q = 1 - 2*.16/n, 1 - 1/n
    constant = n/(2*n - 1)
    now, name = list(range(n)), ["convention"]*(n//2) + ["sticking_stayed"]*(n//4) + ["coin_stayed"]*(n//4)
    last, seen = {}, {}
    conventions = first = second = 0.
    errors, tests = [], defaultdict(lambda: [0., 0., 0., 0.])
    for t, pair in enumerate(data):
        if t == change:
            # A new cause has not been seen. One that stays keeps the time of its last pull.
            now, name = places, layout(n, places)
            last = {p: at for p, at in last.items() if p >= n//2 and places[p] == p}
            seen, conventions = {}, 0.
            first = sum(q**(t - 1 - at) for at in last.values())
            second = sum(q**(2*(t - 1 - at)) for at in last.values())
        # Handles: eight a group with (1/2 r^k)^2, two a sticking drawer with (c - 1 + q^k)^2.
        conventions, first, second = conventions*r*r, first*q, second*q*q
        errors.append((8*conventions/4 + 2*(n//4*(constant-1)**2 + 2*(constant-1)*first + second))/(2*n))
        action, obs = pair >> 1, pair & 1
        drawer, handle = action >> 1, action & 1
        place, kind = now[drawer], name[drawer]
        cause = place//4 if place < n//2 else place
        at = last.get(cause)
        if place < n//2:
            power = 0. if at is None else r**(t - at)
            says = handle ^ (place & 1) ^ seen.get(cause, 0) ^ 1
            p = .5 + power/2 if says else .5 - power/2
            seen[cause] = handle ^ (place & 1) ^ 1 ^ obs
            conventions += 1 - power*power
        elif place < 3*n//4:
            power = 0. if at is None else q**(t - at)
            p = 1 - power
            first += 1 - power
            second += 1 - power*power
        else:
            p = .5
        if place < 3*n//4:
            last[cause] = t
        # Against the chances themselves, and against how far they lean.
        own = tests[t >= change, kind]
        own[0] += obs - p
        own[1] += p*(1 - p)
        own[2] += (obs - p)*(p - .5)
        own[3] += p*(1 - p)*(p - .5)**2
        if p == 1 and not obs:
            raise ValueError("MISMATCH an impossible outcome")
    return errors, {key: (a/sqrt(b), c/sqrt(d) if d else 0.) for key, (a, b, c, d) in tests.items()}


def calm(tests):
    """No statistic may stray by five standard deviations. There are at most sixteen a stream."""
    for key, own in tests.items():
        if max(map(abs, own)) > 5:
            raise ValueError(f"MISMATCH outcomes against the filter {key} {own}")


def constant_errors(record, sums, origin):
    """The blocks' own figure for the constant answer against the filter worked out here."""
    for b in (*record["blocks"], *([record["final"]] if record["final"] else [])):
        start = origin + 1 + b[0]
        if not isclose(b[5], (sums[start+block] - sums[start])/block, rel_tol=1e-9):
            raise ValueError(f"MISMATCH the constant answer's error at {b[0]} from {origin}")


def expected(n, settings, phase):
    """What each arm's command must say, whatever settings.json says."""
    base = json.loads(Path("runs/e2-fresh/settings.json").read_text())["commands"][str(n)]
    out = {}
    if not removing.keys() <= settings["arms"].keys():
        raise ValueError("MISMATCH arms that remove items")
    for arm, own in settings["arms"].items():
        source, start = own["source"], own["start"]
        usual = [16] if source in ("trace", "gru") else [16, 64]
        says = own["start"], own.get("words", ""), own["sizes"], own.get("trial_sizes", own["sizes"])
        if arm in removing and says != removing[arm]:
            raise ValueError(f"MISMATCH arm {arm} that removes items")
        if arm not in removing and (start not in ("kept", "fresh", "steps") or says[1:] != ("", usual, usual)):
            raise ValueError(f"MISMATCH arm {arm}")
        if arm.split("-")[0] != source or (start == "steps") != bool(own.get("control")):
            raise ValueError(f"MISMATCH arm {arm}")
        if n in says[3 if phase == "trial" else 2]:
            words = [w for w in base[older[source]].split() if not w.startswith("after=")]
            if source == "handed":
                words[2] = str(5*n//8)
            if source == "lean":
                words.append("copies=first")
            out[arm] = [*words, *own.get("words", "").split(), f"change={before*n}:{start}"]
    return out


def items_of(n, r, places, names, source, change, deleted=False):
    """Counts of items by what the change did to the drawer they sit on. [change] is its step,
    or None for a new learner. A test admits found items on the last pull before the change
    at the latest, while handed ones arrive with the change, under the same step."""
    kept = change is not None
    since = change + (source in seekers) if kept else 0
    made = [d for d in range(n) if names[d] in ("convention", "sticking_new")]

    def cause(host):
        p = places[host//2]
        return None if names[host//2][:4] == "coin" else f"{p//4}" if p < n//2 else p
    new = {cause(2*d) for d in made}
    live = [(v["host"], v["born"]) for v in r["items"]]
    late = {cause(h) for h, born in live if born >= since} & new
    old = {cause(h) for h, _ in live} - new - {None}
    out = dict(items=len(live), items_since=sum(born >= since for _, born in live),
               stale=sum(born < since and names[h//2] in ("convention", "sticking_new", "coin_new") for h, born in live),
               coin_items=sum(cause(h) is None for h, _ in live), new_causes=len(new), new_covered=len(late),
               covered=len(late) + len(old), admissions=len({e[0] for e in r["growth"]["events"] if e[0] >= since}))
    if kept:
        held = {v["host"] for v in r["before"]["items"]}
        out.update(before_items=len(held), fewest_free=min(
            sum(a not in held for d in range(n) if names[d] == "convention" and places[d]//4 == g for a in (2*d, 2*d+1)) for g in range(n//8)))
        if source == "lean":
            held |= {a for v in r["before"]["items"] for a in v.get("selected", [])}
            out.update(fewest_open=min(sum(a not in held for d in range(n) if names[d] == "convention" and places[d]//4 == g
                                           for a in (2*d, 2*d+1)) for g in range(n//8)))
    if "removals" in r:
        gone = [(at, host, born, by) for at, host, born, by in r["removals"]]
        late = [v for v in gone if kept and v not in map(tuple, r["before"]["removals"])] if kept else gone
        out.update(removed_before=len(gone) - len(late), removed=len(late), copies_removed=len([v for v in late if v[3] is not None]))
        if not deleted:
            stale = [at - change for at, host, born, by in late if by is None and born < since and names[host//2] in
                     ("convention", "sticking_new", "coin_new")] if kept else []
            out.update(stale_removed=len(stale), unchanged_removed=len([v for v in gone if v[3] is None]) - len(stale),
                       last_stale_gone=max(stale, default=0))
    return out


def arrival(r, pin):
    if r["failed"] is not None:
        if (r["T"], r["fine"]) != (None, None):
            raise ValueError("MISMATCH arrival of a failed run")
        return None, None
    out = arrives(doubling(r["blocks"]), pin), arrives(r["blocks"], pin)
    if out != (r["T"], r["fine"]):
        raise ValueError("MISMATCH arrival")
    return out


class Pulls:
    """One stretch of a stream, with the steps of each handle's pulls and the looks at them."""

    def __init__(self, n, data):
        self.n, self.data, self.steps, self.known = n, data, {}, {}

    def of(self, host, start, end=inf):
        """The steps after start and up to end at which the host is pulled."""
        if host not in self.steps:
            self.steps[host] = [m.start() for m in re.finditer(re.escape(bytes([2*host])) + b"|" + re.escape(bytes([2*host+1])), self.data)]
        own = self.steps[host]
        return own[bisect_right(own, start):bisect_right(own, end)]

    def passes(self, at, pulls):
        """Whether each of the pulls matters to the host, by its outcomes at these steps."""
        data, window = self.data, self.n//4
        opened = sum(data[t] & 1 for t in at)

        def nats(k, m):
            return 0. if k == 0 else k*log(k*len(at)/(m*opened))

        def part(k, m):
            shut = m - k
            return nats(k, m) + (0. if shut == 0 else shut*log(shut*len(at)/(m*(len(at) - opened))))
        for a in pulls:
            count, hits = [0, 0, 0], [0, 0, 0]
            for t in at:
                low = max(0, t - window)
                last = max(data.rfind(2*a, low, t), data.rfind(2*a+1, low, t))
                kind = 2 if last < 0 else data[last] & 1
                count[kind] += 1
                hits[kind] += data[t] & 1
            yield sum(map(part, hits, count)) > log(2*self.n/level)

    def looks(self, host, born):
        """The step of the first look, what it chose, and the first later look, of as many labels
        again, at which one of these pulls does not pass."""
        if (host, born) not in self.known:
            again = rebuild(self.data, dict(host=host, born=born, drawers=self.n), f"evidence:{level}:A/8", labels)
            chosen, stale = again.get("selected", []), None
            own = self.of(host, again["looked"] or inf)
            for i in range(0, len(own) - labels + 1, labels):
                if not all(self.passes(own[i:i+labels], chosen)):
                    stale = own[i+labels-1]
                    break
            self.known[host, born] = again["looked"], chosen, stale
        return self.known[host, born]


def lives(r):
    """Host, admission, removal and speaker of every item there was, replayed in order. Each
    new item takes the first place after those alive. An item goes before others are admitted
    at the same step, but one that the change deletes goes after them."""
    change = r["before"]["head_updates"] if r.get("before") else None
    deleted = r["removals"][len(r["before"]["removals"]):] if change else []
    steps = [(at, 1, host, slot) for at, host, slot, *_ in r["growth"]["events"]]
    steps += [(at, 2 if at == change and [at, host, born, by] in deleted else 0, host, (born, by)) for at, host, born, by in r["removals"]]
    alive, out = {}, []
    for at, comes, host, more in sorted(steps, key=lambda v: v[:2]):
        if comes == 1:
            if host in alive or more != len(alive):
                raise ValueError("MISMATCH place of an item")
            alive[host] = life = dict(host=host, born=at, gone=None, by=None)
            out.append(life)
        elif host not in alive or alive[host]["born"] != more[0] or (more[1] is not None and more[1] not in alive):
            raise ValueError("MISMATCH removal of an item that is not there")
        else:
            alive.pop(host).update(gone=at, by=more[1])
    if [(v["host"], v["born"]) for v in out if v["gone"] is None] != [(v["host"], v["born"]) for v in r["items"]]:
        raise ValueError("MISMATCH items left")
    return out


def lawful(r, pulls, copies, weed, change=None):
    """Hold every removal against the rules, by the looks worked out here. Change is the step at
    which every item goes, if it does. Return how many items there were."""
    every = lives(r)
    looked, chosen, stale = ({(v["host"], v["born"]): pulls.looks(v["host"], v["born"])[i] or (() if i == 1 else inf) for v in every} for i in range(3))
    key = lambda v: (v["host"], v["born"])
    # Ends in order of time, since who speaks depends on who went before.
    ends = {}
    for at, _, v in sorted(((looked[key(v)], i, v) for i, v in enumerate(every)), key=lambda x: x[:2]):
        # A look by v takes the copies that watch then, if v was still there to look.
        if copies and at < ends.get(key(v), (inf,))[0] and (change is None or at <= change or v["born"] > change):
            for w in every:
                if w["born"] < at < looked[key(w)] and w["host"] in chosen[key(v)] and w is not v and key(w) not in ends and (
                        change is None or w["born"] > change or at <= change):
                    ends[key(w)] = at, v["host"]
    for v in every:
        k = key(v)
        if k not in ends and weed and stale[k] < inf:
            ends[k] = stale[k], None
        if change is not None and v["born"] <= change and (k not in ends or ends[k][0] > change):
            ends[k] = change, None
        if (v["gone"], v["by"]) != ends.get(k, (None, None)):
            raise ValueError(f"MISMATCH removal of {k}: {v['gone'], v['by']}, not {ends.get(k)}")
    for v in every if copies else ():
        for s in every:
            if s is not v and v["host"] in chosen[key(s)] and looked[key(s)] <= v["born"] < (s["gone"] or inf):
                raise ValueError("MISMATCH an item for a handle that was spoken for")
    return len(every)


def audit(r, own, stretches, change):
    """Hold the removals of a run against the rules of its arm. One that failed saw the pulls up
    to its last whole step, and deleted its items only if it came to the change."""
    pulls = stretches["fresh" if own["start"] == "fresh" else "kept"]
    if r["failed"] is not None:
        pulls = Pulls(pulls.n, pulls.data[:r["failed"]+1])
    deleted = own["start"] == "deleted" and (r["failed"] is None or r["failed"] >= change)
    return lawful(r, pulls, own["source"] == "lean", own.get("words") == "stale=remove", change if deleted else None)


def mistaken(n, r, places, pulls, split):
    """Of the items that went by their own look though their cause had not changed, how many
    there were and how many had chosen a pull that does not touch the cause."""
    kept, out = r["before"] is not None, []
    for at, host, born, by in r["removals"]:
        new = born >= split - 1 if kept else True
        if by is not None or (kept and not new and at > split - 1 and (host//2 < n//2 or places[host//2] != host//2)):
            continue
        at_place = places if new else range(n)
        cause = lambda a: at_place[a//2]//4 if at_place[a//2] < n//2 else at_place[a//2]
        out.append(any(cause(a) != cause(host) for a in pulls.looks(host, born)[1]))
    return len(out), sum(out)


def weigh(n, source, r, data, pulls=None, weed=False):
    """Weights, updates and fits. While a handle has an item it has no creation test, and gets
    one again when the item goes. An item that went had trained after its look, on its last
    label too. One that goes on looking keeps two counts for each pull and outcome and two sums."""
    if "removals" not in r:
        fresh.weighed(n, older[source], r, data)
        return
    gone = [v for v in lives(r) if v["gone"] is not None]
    idle = sum(len(pulls.of(v["host"], v["born"], v["gone"])) for v in gone)
    trained = sum(len(pulls.of(v["host"], at, v["gone"])) for v in gone for at in [pulls.looks(v["host"], v["born"])[0]] if at is not None and at < v["gone"])
    again = sum(v["looked"] is not None for v in r["items"])*(8*n + 2) if weed else 0
    fresh.weighed(n, older[source], dict(r, test_fits=r["test_fits"] + idle, source_updates=r["source_updates"] - trained,
                                         source_auxiliary=r["source_auxiliary"] - again), data)


def same_until(end, one, other, origin):
    """Two runs that must agree on everything before a step. Blocks count from origin."""
    for a, b in (([e for e in r["growth"]["events"] if e[0] < end] for r in (one, other)),
                 ([b for b in r["blocks"] if origin + b[0] + block < end] for r in (one, other))):
        if a != b:
            raise ValueError(f"MISMATCH two runs before step {end}")


def beside_kept(runs, split):
    """The arms that remove items against the arms of their source that keep them."""
    for arm, (start, words, *_) in removing.items():
        kept = runs.get(f"{arm.split('-')[0]}-kept")
        if arm not in runs or start == "fresh" or arm == "lean-kept" or None in (kept["before"]["final"], runs[arm]["before"]["final"]):
            continue
        own, other = runs[arm]["before"], kept["before"]
        first = min((at for at, _, _, by in runs[arm]["removals"] if by is None), default=inf)
        if start == "deleted" or first >= split:
            skip = {*timing, "removals", "silenced_by_host", *(["source_auxiliary"] if words else [])}
            if {k: v for k, v in own.items() if k not in skip} != {k: v for k, v in other.items() if k not in skip}:
                raise ValueError(f"MISMATCH {arm} before the change")
        same_until(first, own, other, 0)
        if words:
            same_until(first, runs[arm], kept, split)


def read(n, own, r, pin, data, places, names, pulls=None):
    kept, split = own["start"] != "fresh", before*n + 1
    earlier = r["before"]
    if (earlier is not None) != kept:
        raise ValueError("MISMATCH start")
    out = dict(mates=mean(sum(d//4 == e//4 and places[d]//4 == places[e]//4 for e in range(n//2)) - 1 for d in range(n//2)),
               failed_at=r["failed"], before_T=None, before_fine=None)
    seen = data if kept else data[split:]
    if kept:
        out["before_T"], out["before_fine"] = arrival(earlier, pin)
        if earlier["failed"] is None:
            out["before_D"] = earlier["final"][1]
            weigh(n, own["source"], earlier, data[:split], pulls, own.get("words") == "stale=remove")
    out["T"], out["fine"] = arrival(r, pin)
    if r["failed"] is not None:
        return out
    grid = [round(1000*2**(j/4)) for j in range(80)]
    for run, length in ((earlier, before*n), (r, after*n)):
        if run is not None and ([b[0] for b in run["blocks"]] != [t for t in grid if t + block <= length] or run["final"][0] != length - block):
            raise ValueError("MISMATCH checks")
    # The blocks list a part once: groups in order, then the places of the other drawers.
    part = {(p//4 if p < n//2 else n//8 + p - n//2): names[d] for d, p in enumerate(places)}
    errors = {k: mean(d for i, d in enumerate(r["final"][6]) if part[i] == k) for k in classes}
    if not isclose(r["final"][1], errors["convention"]/2 + sum(errors[k] for k in classes[1:])/8, rel_tol=1e-9):
        raise ValueError("MISMATCH errors by class")
    out.update(D=r["final"][1], below=int(r["final"][1] < pin), first_D=r["blocks"][0][1], second_half=r["selection"], **errors)
    weigh(n, own["source"], r, seen, pulls, own.get("words") == "stale=remove")
    out.update((k, r[k]) for k in ("head_weights", "source_weights", "source_auxiliary", "test_weights", "head_updates", "source_updates",
                                   "test_fits", "processor_seconds", "steps_per_second", "peak_heap_bytes"))
    if own["source"] in ("handed", *seekers):
        out.update(items_of(n, r, places, names, own["source"], before*n if kept else None, own["start"] == "deleted"))
    return out


def handed_over(n, r, places, names):
    """The first free handle of each cause that the change made, in the order of its places."""
    old = {8*g for g in range(n//8)} | {2*d for d in range(n//2, 3*n//4)}
    at = {p: d for d, p in enumerate(places)}
    want = [next(h for h in (2*at[4*g+i] + s for i in range(4) for s in (0, 1)) if h not in old) for g in range(n//8)]
    want += [2*at[p] for p in range(n//2, 3*n//4) if names[at[p]] == "sticking_new"]
    got = [e[1] for e in r["growth"]["events"] if e[0] == before*n]
    if got != want or len(r["growth"]["events"]) != len(old) + len(want):
        raise ValueError("MISMATCH items handed over")


def one(job):
    """Everything about one stream."""
    phase, n, seed, settings, pin = job
    folder, split = root / phase / f"{n}-{seed}", before*n + 1
    stream = json.loads((folder / "stream.json").read_text())
    command = [generator, "--generate-change", str(n), "4", str(seed), str(before*n), str(after*n)]
    data, made = subprocess.check_output(command), stream["result"]
    usual = subprocess.check_output([generator, "--generate", str(n), "4", str(seed), str(before*n)])
    sums = [hashlib.sha256(x).hexdigest() for x in (data, data[:split], data[split:], usual)]
    if (stream["command"] != command or [stream["sha256"], made["sha256"], made["before_sha256"], made["after_sha256"], made["before_sha256"]]
            != [sums[0], *sums]):
        raise ValueError(f"MISMATCH stream {folder.name}")
    places = made["places"]
    names = layout(n, places)
    errors, tests = filtered(n, places, data, split)
    calm(tests)
    total = [0.]
    for e in errors:
        total.append(total[-1] + e)
    rows, programs, commits, items, crossed, runs, lived = {}, {stream["program"]}, {stream["commit"]}, {}, 0, {}, 0
    odd = [0, 0]
    stretches = dict(kept=Pulls(n, data), fresh=Pulls(n, data[split:]))
    for arm, words in expected(n, settings, phase).items():
        record, own = json.loads((folder / f"{arm}.json").read_text()), settings["arms"][arm]
        if record["command"] != [generator, str(n), "4", str(seed), str(after*n), *words] or record["sha256"] != stream["sha256"]:
            raise ValueError(f"MISMATCH run of {arm} on {folder.name}")
        r = record["result"]
        if r["places"] != places or r["stream_digest"] != hashlib.md5(data).hexdigest():
            raise ValueError(f"MISMATCH stream of {arm} on {folder.name}")
        programs.add(record["program"])
        commits.add(record["commit"])
        pulls, runs[arm] = stretches["fresh" if own["start"] == "fresh" else "kept"], r
        rows[arm] = read(n, own, r, pin, data, places, names, pulls)
        if "removals" in r:
            lived += audit(r, own, stretches, split - 1)
            if own.get("words"):
                odd = [a + b for a, b in zip(odd, mistaken(n, r, places, pulls, split))]
        constant_errors(r, total, split)
        if r["before"]:
            constant_errors(r["before"], total, 0)
        if arm == "handed-kept" and r["failed"] is None:
            handed_over(n, r, places, names)
        choice = dict(w.split("=", 1) for w in words if "=" in w)
        for end, run in (((split, r["before"]) if r["before"] else (0, None)), (len(data), r)):
            offset = split if own["start"] == "fresh" else 0
            for v in run["items"] if run and run["failed"] is None and "items" in run else ():
                key = offset, end, v["host"], v["born"]
                if key not in items:
                    items[key] = rebuild(data[offset:end], dict(v, drawers=n), choice["group"], int(choice["look"]))
                if {k: v.get(k) for k in items[key]} != items[key]:
                    raise ValueError(f"MISMATCH item {key} of {arm}")
                crossed += v["looked"] is not None and end == len(data) and not offset and v["born"] < split <= v["looked"]
    beside_kept(runs, split)
    return n, seed, rows, programs, commits, len(items), crossed, lived, odd, max(max(map(abs, t)) for t in tests.values())


def total_row(arm, own, runs):
    """The row of table.csv for one arm at one size."""
    kept = own["start"] != "fresh"
    out = dict(seeds=len(runs), failed=sum(r["failed_at"] is not None for r in runs))
    for grid in ("T", "fine"):
        times = sorted(r[grid] for r in runs if r[grid] is not None)
        out.update(zip((f"{grid}_arrivals", f"{grid}_low", f"{grid}_median", f"{grid}_high"), (len(times), *spread(times))))
        if kept:
            out[f"before_{grid}_arrivals"] = sum(r[f"before_{grid}"] is not None for r in runs)
    if kept:
        out["before_and_after"] = sum(None not in (r["before_fine"], r["fine"]) for r in runs)
    for k in ("D", *classes):
        missed = [r[k] for r in runs if r["fine"] is None and r["failed_at"] is None]
        if missed:
            out[f"missed_{k}"] = mean(missed)
    if out["failed"]:
        return out
    out.update({k: mean(r[k] for r in runs) for k in runs[0] if k not in ("failed_at", "T", "fine", "before_T", "before_fine")})
    out["below"] = sum(r["below"] for r in runs)
    return out


def lead(a, b):
    """Streams later in a less those later in b, with the ties. A miss is later than any arrival."""
    late = [(inf if x is None else x) - (inf if y is None else y) if (x, y) != (None, None) else 0 for x, y in zip(a, b, strict=True)]
    return dict(later=sum(v > 0 for v in late), tied=late.count(0), earlier=sum(v < 0 for v in late))


def pair(a, b):
    joint = [x/y for x, y in zip(a, b) if None not in (x, y)]
    own = [[v for v in x if v is not None] for x in (a, b)]
    return dict(lead(a, b), ratio_of_medians=median(own[0])/median(own[1]) if all(own) else None, joint=len(joint),
                **dict(zip(("low", "median", "high"), spread(joint))))


def judge(arms, earlier, later):
    """The rule of E2 at one size, from each arm's thirty times before and after the change."""
    def most(times):
        count = len(times) - times.count(None)
        return "yes" if count > 15 else "no" if count < 15 else "no verdict"

    def beside(a, b):
        p = lead(later[a], later[b])
        d = p["later"] - p["earlier"]
        return "slower" if d >= 12 else "faster" if d <= -12 else (
            "no clear difference" if most(later[a]) == "yes" == most(later[b]) else "no verdict")
    if any(len(v) != 30 for v in (*earlier.values(), *later.values())):
        raise ValueError("MISMATCH number of seeds")
    out = {}
    for arm in later:
        source = arms[arm]["source"]
        if arms[arm]["start"] == "fresh":
            out[arm] = dict(recovers=most(later[arm]))
            continue
        out[arm] = dict(control=bool(arms[arm].get("control")), judged=most(earlier[f"{source}-kept"]) == "yes")
        if out[arm]["judged"]:
            rivals = [f"{source}-fresh"] + ["found-deleted"]*(source == "found" and "found-deleted" in later and arm != "found-deleted")
            out[arm].update(recovers=most(later[arm]), against={rival: beside(arm, rival) for rival in rivals})
            if arms[arm].get("words") == "stale=remove":
                versus = out[arm]["against"][f"{source}-fresh"]
                bad, good = out[arm]["recovers"] == "no" or versus == "slower", out[arm]["recovers"] == "yes" and versus != "no verdict"
                out[arm]["enough"] = "no" if bad else "yes" if good else "undecided"
    says = out["found-kept"].get("against", {})
    out["garbage collection"] = {
        "slower": "first" if says.get("found-deleted") == "slower" else "not shown to be the items",
        "faster": "what was built helps", "no clear difference": "need not come first"}.get(says.get("found-fresh"), "undecided")
    return out


def main(phase):
    settings, series = json.loads((root / "settings.json").read_text()), phase == "series"
    pin, prefix = fresh.pins(Path("reference/expected.txt").read_text()), "" if series else "trial-"
    seeds = range(20241, 20271) if series else range(20031, 20034)
    if (settings["before"], settings["after"]) != (before, after):
        raise ValueError("MISMATCH lengths")
    arms, runs, programs, commits = settings["arms"], defaultdict(list), set(), set()
    own = [(phase, n, seed, settings, pin[n]) for n in (64, 16) for seed in seeds]
    with ProcessPoolExecutor(max_workers=2) as pool:
        for n, seed, rows, made_by, at, count, crossed, lived, odd, worst in pool.map(one, own):
            programs |= made_by
            commits |= at
            for arm, row in rows.items():
                runs[n, arm].append(row)
            print(f"{n}-{seed}: stream, filter and {len(rows)} runs agree, {count} items rebuilt, {crossed} looks across the change, "
                  f"{lived} items came and went as they should, "
                  f"{odd[0]} went from an unchanged cause and {odd[1]} of them had chosen a wrong pull, "
                  f"outcomes within {worst:.1f} standard deviations", flush=True)
    if len(programs) != 1:
        raise ValueError("MISMATCH programs")
    if series:
        fresh.frozen(commits)
    by_seed, by_arm = fresh.rows(f"{prefix}seeds.csv", "drawers", "arm", "seed"), fresh.rows(f"{prefix}table.csv", "drawers", "arm")
    if len(by_seed) != sum(map(len, runs.values())) or set(by_arm) != {(str(n), arm) for n, arm in runs}:
        raise ValueError("MISMATCH rows")
    for (n, arm), rows in runs.items():
        for seed, row in zip(seeds, rows, strict=True):
            compare(by_seed[str(n), arm, str(seed)], row, f"{arm} on {n}-{seed}")
        compare(by_arm[str(n), arm], total_row(arm, arms[arm], rows), f"{arm} at {n}")
    pairs = {}
    for (n, arm) in runs:
        if arms[arm]["start"] != "fresh":
            source = arms[arm]["source"]
            for other in [f"{source}-fresh"] + ["found-deleted"]*(source == "found" and "found-deleted" in arms and arm != "found-deleted"):
                for grid in ("T", "fine"):
                    pairs[str(n), grid, arm, other] = pair(*([r[grid] for r in runs[n, a]] for a in (arm, other)))
    written = fresh.rows(f"{prefix}pairs.csv", "drawers", "grid", "arm", "against")
    if set(written) != set(pairs):
        raise ValueError("MISMATCH pairs")
    for key, row in pairs.items():
        compare(written[key], row, " ".join(key))
    print("tables and pairs agree", programs, commits, flush=True)
    if series:
        again = {}
        for n in (16, 64):
            here = [arm for arm in arms if (n, arm) in runs]
            again[str(n)] = judge(arms, {a: [r["before_fine"] for r in runs[n, a]] for a in here if arms[a]["start"] != "fresh"},
                                  {a: [r["fine"] for r in runs[n, a]] for a in here})
        if again != json.loads((root / "verdict.json").read_text()):
            raise ValueError("MISMATCH verdict")
        print("verdicts agree", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=["trial", "series"], default="series")
    main(parser.parse_args().phase)
