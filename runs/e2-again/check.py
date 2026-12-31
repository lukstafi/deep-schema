"""Check the records, tables and verdict of runs/e2-again without study.py, tables.py or rule.py.

Make every stream again and compare its digests. For each learner of the faster search rebuild from
the stream alone what each handle saw: the looks of 1,024 of its own labels, the choice with which
each item came, and the step at which an item had lost a pull. With watch=again the looks go on from
the first pull, or from the change for a new learner. With watch=waiting there is one from there, and
then those of an item from its admission. The record must have the same choices and the same
removals, an item must keep the pulls it came with, and there must be no item for a handle that another item spoke for or with an empty choice. The items of the
recorded search are held to the rules of runs/e2-change/check.py.

Then find the arrivals from the saved errors, with every check of both grids in its place, count the items, and compute every column of both
tables and the verdict. settings.json must have been the same at every record's commit as it is now,
and one program must have made them all. The arms that ran before are held against their records, and the four replays must name records that
have not changed since.

Boundary: nothing here learns. A learner's errors and when it asked are what the run printed. Reads
fixed records and writes nothing. Runs only the generator built in this checkout, for up to three
streams at once.
"""
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import csv
import hashlib
import importlib.util
import json
from math import exp, inf, isclose, log
from pathlib import Path
import runpy
import subprocess


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    out = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(out)
    return out


pair, world_check = module("pair_check", "runs/e2-pair/check.py"), module("change_check", "runs/e2-change/check.py")
found = runpy.run_path("runs/e2-search/check.py")
need, exe, pins = pair.need, pair.exe, pair.pins
root = Path("runs/e2-again")
settings = json.loads((root / "settings.json").read_text())
sizes, seeds, labels = (16, 64), (20031, 20032, 20033), 1024
machine, grids = ("ocaml", "host_id", "processor_seconds", "steps_per_second", "peak_heap_bytes"), ("finest", "fine", "T")
faster = "step=centred stale=remove evidence=chosen watch=again"
runs = {("usual", "waiting"), ("usual", "again"), ("changed", "slower"), ("changed", "again"), ("changed", "again-fresh"), ("changed", "narrow"),
        ("shifted", "slower"), ("shifted", "again"), ("long", "again")}
at_change = {"changed": 65536, "shifted": 66560}
searching, block = {"again", "again-fresh", "narrow"}, 10000


def arrival(blocks, pin):
    """The first check from which the error stays below the pin."""
    first = None
    for at, error, *_ in blocks:
        first = None if not error < pin else at if first is None else first
    return first


def starts(per, steps):
    """The checks of a grid: whole numbers nearest 1000 x 2^(j/per) that leave room for a block."""
    out = []
    while (at := round(1000*2**(len(out)/per))) + block <= steps:
        out.append(at)
    return out


def before(a, b):
    """Whether one time is earlier than another. A miss is None and comes last."""
    return a is not None and (b is None or a < b)


def middle(times):
    return sorted(times, key=lambda t: (t is None, t))[1]


def beside(new, old):
    need(len(new) == len(old) == 3 and [r["seed"] for r in new] == [r["seed"] for r in old], "three streams")
    share = {k: exp(sum(log(a[k]) - log(b[k]) for a, b in zip(new, old))/3) for k in ("D", "second_half")}
    later = sum(before(b["finest"], a["finest"]) for a, b in zip(new, old))
    earlier = sum(before(a["finest"], b["finest"]) for a, b in zip(new, old))
    return dict(later=later, tied=3 - later - earlier, earlier=earlier, ratios=share,
                medians={g: [middle([r[g] for r in own]) for own in (new, old)] for g in grids})


def early(new, old):
    out = beside(new, old)
    recovers = 3 - [r["finest"] for r in new].count(None)
    if out["later"] > 1:
        says = "no"
    elif out["later"] == 0 and recovers == 3 and None not in [r["before_finest"] for r in new]:
        says = "yes"
    else:
        says = "cannot tell"
    return dict(out, says=says, recovers=recovers)


def fresh(new, start, most):
    out = beside(new, start)
    one, two = out["medians"]["finest"]
    return dict(out, not_late=one is not None and (two is None or one <= two*most))


def keeps(new, old, most):
    out, fails = beside(new, old), []
    out = dict(ratios=out["ratios"], medians=out["medians"], arrive={})
    for k in ("missed", "not_ready", "coin_items", "wrongly_removed"):
        out[k] = sum(r[k] for r in new)
        fails += [k]*(out[k] > 0)
    out["copies_made"] = [sum(r["copies_made"] for r in own) for own in (new, old)]
    fails += ["copies_made"]*(out["copies_made"][0] > out["copies_made"][1])
    out["ready"] = [[a["ready"], b["ready"]] for a, b in zip(new, old)]
    fails += ["ready"]*any(before(b, a) for a, b in out["ready"])
    for g in grids:
        out["arrive"][g] = [3 - [r[g] for r in own].count(None) for own in (new, old)]
        fails += [g]*(out["arrive"][g][0] < out["arrive"][g][1] or before(*reversed(out["medians"][g])))
    fails += [k for k in ("D", "second_half") if out["ratios"][k] > most]
    return dict(out, fails=fails, yes=not fails)


def part_of(n, places, a):
    """The cause of a handle, from the place of its drawer. A coin has none."""
    p = places[a//2]
    return p//4 if p < n//2 else p if p < 3*n//4 else None


def items(n, r, places, since, held):
    """The counts of tables.py, from a walk through all that came and went in order of time."""
    still = list(range(n))
    part = {a: part_of(n, places, a) for a in range(2*n)}
    was = {a: part_of(n, still, a) for a in range(2*n)}
    truth = defaultdict(set)
    for a, c in part.items():
        if c is not None:
            truth[c].add(a)
    changed = {c for c in truth if any(was[a] != c for a in truth[c])}
    chose = {(host, at): set(own) for at, host, own in r.get("choices", [])}
    looked = {k: k[1] for k in chose}
    for v in ((r.get("before") or {}).get("items", [])) + r["items"]:
        if v["looked"] is not None:
            looked[v["host"], v["born"]], chose[v["host"], v["born"]] = v["looked"], set(v["selected"])
    # At one step items go before others come. The look of an item that came unread is a step of its own.
    walk = [(at, 0, "gone", (host, born), by) for at, host, born, by in r["removals"]] if "removals" in r else []
    walk += [(at, 1, "came", (host, at), None) for at, host, *_ in r["growth"]["events"]]
    walk += [(at, 2, "looked", k, None) for k, at in looked.items()]
    alive, seen, spell, covered, crowd = set(), set(), {}, {}, len(held)
    out = dict.fromkeys(("made", "copies_made", "coin_items", "wrongly_removed", "stale_removed", "corrected", "removed_unread", "copies_removed"), 0)
    firsts, lasts, wrong, short, last_stale = [], [], 0, 0, None

    def stands(k):
        return part[k[0]] is not None and (k[1] > since or k in held and part[k[0]] not in changed)
    reads = set()
    for at, _, what, k, by in sorted(walk, key=lambda w: w[:2]):
        late, cause = at > since, part[k[0]]
        if what == "came":
            if late:
                out["made"] += 1
                out["coin_items"] += cause is None
                out["copies_made"] += cause is not None and any(stands(o) and part[o[0]] == cause for o in alive)
                firsts.append(at - since)
                if k in chose:
                    wrong += not chose[k] <= truth.get(cause, set())
                    short += not truth.get(cause, set()) <= chose[k]
            alive.add(k)
            if stands(k):
                seen.add(cause)
        elif what == "looked":
            if k in alive:
                reads.add(k)
        else:
            alive.discard(k)
            reads.discard(k)
            if late and by is None:
                right = truth.get(cause, set())
                name = "removed_unread" if k not in chose else "wrongly_removed" if chose[k] <= right else "stale_removed" if k[1] <= since else "corrected"
                out[name] += 1
                if name == "stale_removed":
                    last_stale = at - since
            elif late:
                out["copies_removed"] += 1
                out["wrongly_removed"] += cause is None or cause != part[by]
        now = {part[o[0]] for o in reads if stands(o)}
        for c in truth:
            if c not in now:
                # A gap that opens and closes at one step is none.
                if c in spell:
                    covered[c] = at, spell.pop(c)
            elif c not in spell:
                gap = covered.get(c)
                spell[c] = gap[1] if gap and gap[0] == at else at
        if late:
            crowd = max(crowd, len(alive))
    for c in truth:
        if any(stands(k) and part[k[0]] == c for k in held):
            seen.add(c)
    ends = [k for k in alive if k in chose]

    def last(which):
        own = [spell.get(c) for c in truth if which(c)]
        return None if None in own else max(max(own) - since, 0)
    out.update(missed=len(truth) - len(seen), not_ready=len(truth) - len(spell), ready=last(lambda c: True), ready_convention=last(lambda c: c < n//8),
               ready_sticking=last(lambda c: c >= n//2), last_stale=last_stale, first_made=min(firsts, default=None), last_made=max(firsts, default=None),
               items=len(alive), wrong_left=sum(not chose[k] <= truth.get(part[k[0]], set()) for k in ends),
               short_left=sum(not truth.get(part[k[0]], set()) <= chose[k] for k in ends), most_items=crowd, refused=sum(r["growth"]["refusals_by_host"]))
    if "choices" in r:
        out.update(wrong_choices=wrong, short_choices=short)
    return out


def snapshot(r, since):
    """What was there at the change is what the whole history says was there."""
    start, every = r["before"], world_check.lives(r)
    need(start["head_updates"] == since, "the length of the part before the change")
    there = [(v["host"], v["born"]) for v in every if v["born"] <= since and not (v["gone"] and v["gone"] <= since)]
    need([(v["host"], v["born"]) for v in start["items"]] == there, "the items at the change")
    need(start["growth"]["events"] == [e for e in r["growth"]["events"] if e[0] <= since], "the items made before the change")
    need(start["removals"] == [e for e in r["removals"] if e[0] <= since], "the items gone before the change")
    need(start.get("choices", []) == [c for c in r.get("choices", []) if c[0] <= since], "the choices before the change")


def lawful(n, r, data, narrow):
    """Every choice and every removal of the faster search, from the stream."""
    pulls = world_check.Pulls(n, data)
    every, chose = world_check.lives(r), {(at, host): own for at, host, own in r["choices"]}
    need(len(chose) == len(every) == len(r["choices"]), "a choice for each item")
    for v in [*(r.get("before") or {}).get("items", []), *r["items"]]:
        need(v["selected"] == chose[v["born"], v["host"]] and v["looked"] == v["born"], f"the item of {v['host']} keeps its pulls")
    ended = {}
    for v in every:
        host, born = v["host"], v["born"]
        own = pulls.of(host, 0)
        # The looks that this handle has ended by the item's admission. In the narrow form there are the
        # first and those of earlier items, and an earlier item's last look is the newest.
        if narrow:
            last = ended.get(host) or own[:labels]
        else:
            whole = [own[i:i+labels] for i in range(0, len(own) - labels + 1, labels)]
            last = max((w for w in whole if w[-1] <= born), key=lambda w: w[-1], default=[])
        need(len(last) == labels and last[-1] <= born, f"item of {host} at {born} before a look")
        right = [a for a, ok in zip(range(2*n), pulls.passes(last, range(2*n))) if ok]
        need(right == chose[born, host] and right, f"choice of {host} at {born}: {chose[born, host]}, not {right}")
        later = pulls.of(host, born) if narrow else own
        ends = [later[i:i+labels] for i in range(0, len(later) - labels + 1, labels)]
        gone = next((w for w in ends if w[-1] > born and not all(pulls.passes(w, right))), None)
        need((v["gone"], v["by"]) == (gone and gone[-1], None), f"end of {host} from {born}: {v['gone']}, not {gone and gone[-1]}")
        if gone:
            ended[host] = gone
    for v in every:
        for s in every:
            need(s is v or v["host"] not in chose[s["born"], s["host"]] or not s["born"] <= v["born"] < (s["gone"] or inf) or (
                s["born"] == v["born"] and every.index(s) > every.index(v)), f"an item for {v['host']}, which {s['host']} spoke for")
    return len(every)


def words(n, world, arm):
    own = settings["arms"][arm]
    if arm == "waiting":
        return [*found["words"](n, "first-half", "waiting"), "grid=16"]
    if world == "usual":
        base = [w for w in found["words"](n, "first-half", "waiting") if not w.startswith("after=")]
        return [*base[:-1], "stale=remove", "watch=again", "grid=16"]
    changes = [] if world == "long" else [f"change={at_change[world]*n}:{'fresh' if arm == 'again-fresh' else 'kept'}"]
    return [*pair.words[str(n)]["lean"].split(), *own["words"].split(), "grid=16", *changes]


def strip(r):
    return {k: strip(v) if isinstance(v, dict) else v for k, v in r.items() if k not in machine and k not in ("finest", "checks")}


def figures(n, r, places, since, held, start, pin, steps, finely=True):
    blocks, doubled = r["blocks"], set(starts(1, steps))
    need([b[0] for b in blocks] == starts(4, steps) and ("checks" in r) == finely, "the checks of a run")
    own = dict(fine=arrival(blocks, pin), T=arrival([b for b in blocks if b[0] in doubled], pin))
    if "checks" in r:
        own["finest"] = arrival(r["checks"], pin)
        need([c[0] for c in r["checks"]] == starts(16, steps), "the checks of the finer grid")
        need([c[:2] for c in r["checks"] if c[0] in {b[0] for b in blocks}] == [b[:2] for b in blocks], "the usual grid in the finer one")
    need(all(own[k] == r[k] for k in own), "arrivals")
    names = pair.classes(n, places, r["final"][6])
    if start is not None:
        own["before_finest"] = start["finest"]
    return dict(own, D=r["final"][1], second_half=r["selection"], waiting_counters=r.get("waiting_counters"), **names, **items(n, r, places, since, held))


def one(job):
    """All runs on one stream."""
    n, seed, world = job
    long = 196608*n
    command = [exe, "--generate-change", str(n), "4", str(seed), str(at_change[world]*n), str(131072*n)] if world in at_change else [
        exe, "--generate", str(n), "4", str(seed), str(long if world == "long" else 65536*n)]
    data = subprocess.check_output(command)
    sha, md5, folder = hashlib.sha256(data).hexdigest(), hashlib.md5(data).hexdigest(), root / f"{n}-{seed}"
    receipt = json.loads((folder / f"stream-{world}.json").read_text())
    need((receipt["command"], receipt["sha256"], receipt["result"]["sha256"]) == (command, sha, sha), f"stream of {job}")
    rows, made, commits, count, still, pin = {}, {receipt["program"]}, {receipt["commit"]}, 0, list(range(n)), pins()[n]
    for own_world, arm in sorted(runs):
        if own_world != world:
            continue
        where = f"{job} {arm}"
        record = json.loads((folder / f"{world}-{arm}.json").read_text())
        r, length = record["result"], {"usual": 65536*n, "long": long}.get(world, 131072*n)
        need(record["command"] == [exe, str(n), "4", str(seed), str(length), *words(n, world, arm)] and record["sha256"] == sha, f"command or stream of {where}")
        need((r["failed"], r["stream_digest"]) == (None, md5), f"end or stream of {where}")
        made.add(record["program"])
        commits.add(record["commit"])
        old = {("usual", "waiting"): f"runs/e2-search/{n}-{seed}/first-half-waiting.json", ("changed", "slower"): f"runs/e2-pair/{n}-{seed}/lean-weeded-centred.json"}.get((world, arm))
        if old:
            pair.same(strip(r), strip(json.loads(Path(old).read_text())["result"]), f"the record {old}")
        split = at_change[world]*n if world in at_change else None
        seen = data[split+1:] if arm == "again-fresh" else data
        need(("choices" in r) == (arm in searching), f"choices of {where}")
        need((r.get("before") is not None) == (split is not None and arm != "again-fresh"), f"the part before the change of {where}")
        if r.get("before"):
            snapshot(r, split)
        if arm in searching:
            count += lawful(n, r, seen, arm == "narrow")
        elif arm == "slower":
            count += world_check.lawful(r, world_check.Pulls(n, seen), True, True)
        if split is None:
            rows[n, seed, world, arm, "whole"] = dict(figures(n, r, still, 0, set(), None, pin, length), processor_seconds=r["processor_seconds"])
            continue
        start, since, held = r["before"], 0, set()
        places = r["places"]
        world_check.layout(n, places)
        if start is not None:
            rows[n, seed, world, arm, "before"] = figures(n, start, still, 0, set(), None, pin, split)
            since, held = split, {(v["host"], v["born"]) for v in start["items"]}
        last = figures(n, r, places, since, held, start, pin, length)
        if start is not None:
            last["refused"] -= start["growth"]["refused"]
        rows[n, seed, world, arm, "after"] = dict(last, processor_seconds=r["processor_seconds"])
    if world == "long":
        # The long stream begins with the usual one, and there the learner is that of the usual length.
        short, whole = (json.loads((folder / f"{w}-again.json").read_text())["result"] for w in ("usual", "long"))
        need(hashlib.md5(data[:65536*n + 1]).hexdigest() == short["stream_digest"], "the usual stream in the long one")
        need(all(whole[k][:len(short[k])] == short[k] for k in ("checks", "blocks")), "errors on the pulls that both streams have")
        r = json.loads(Path(f"runs/e2-pair/{n}-{seed}/lean-weeded-centred-steady.json").read_text())["result"]
        need(r["stream_digest"] == md5, "the steady stream of e2-pair")
        rows[n, seed, world, "slower", "whole"] = dict(figures(n, r, still, 0, set(), None, pin, long, False), processor_seconds=r["processor_seconds"])
    return rows, made, commits, count


times = ("finest", "fine", "T", "before_finest", "ready", "ready_convention", "ready_sticking", "last_stale", "first_made", "last_made")


def table_row(own):
    out = {}
    for k in dict.fromkeys(k for r in own for k in r):
        there = [r[k] for r in own if r.get(k) is not None]
        if k in times:
            out[f"{k}_streams"], out[k] = len(there), middle([r.get(k) for r in own])
        elif there:
            total = sum(there)
            out[k] = max(there) if k == "most_items" else total/len(there) if isinstance(there[0], float) or k == "waiting_counters" else total
    return out


def replays(program):
    """The commits of the four replays. Each has the command and stream of the older record that it
    repeats, and that record is still what it was then."""
    older = {f"{n}-{seeds[0]}/{name}.json": f"runs/{study}/{n}-{seeds[0]}/{old}.json" for n in sizes for name, study, old in (
        ("usual-waiting", "e2-search", "first-half-waiting"), ("changed-slower", "e2-pair", "lean-weeded-centred"))}
    need({str(p.relative_to(root / "replay")) for p in root.glob("replay/*/*")} == set(older), "replays")
    commits = set()
    for name, path in older.items():
        receipt, old = json.loads((root / "replay" / name).read_text()), json.loads(Path(path).read_text())
        need((receipt["program"], receipt["command"], receipt["sha256"]) == (program, old["command"], old["sha256"]), f"replay {name}")
        need((receipt["result"]["repeats"], receipt["result"]["same"]) == (path, True), f"what {name} repeats")
        then = subprocess.run(["git", "show", f"{receipt['commit']}:{path}"], capture_output=True).stdout
        need(then == Path(path).read_bytes(), f"{path} since its replay")
        commits.add(receipt["commit"])
    return commits


def filled(name, expected, by):
    """A table has each row once and nothing else."""
    with (root / name).open() as f:
        table = list(csv.DictReader(f))
    keys = [tuple(int(row.pop(k)) if k in ("drawers", "seed") else row.pop(k) for k in by) for row in table]
    need(len(keys) == len(set(keys)) and set(keys) == set(expected), f"rows of {name}")
    for key, row in zip(keys, table):
        pair.hold(row, expected[key], f"{key} in {name}")


def main():
    keys = [(n, seed, world) for n in sizes for seed in seeds for world in settings["worlds"]]
    with ProcessPoolExecutor(3) as pool:
        parts = list(pool.map(one, keys[::-1]))
    rows = dict(item for own, *_ in parts for item in own.items())
    need(len(set().union(*(p[1] for p in parts))) == 1, "programs")
    commits = set().union(replays(*parts[0][1]), *(p[2] for p in parts))
    for commit in commits:
        then = subprocess.run(["git", "show", f"{commit}:{root / 'settings.json'}"], capture_output=True).stdout
        need(then == (root / "settings.json").read_bytes(), f"settings at {commit}")
    names = {f"{n}-{seed}/{name}.json" for n in sizes for seed in seeds for name in (*(f"stream-{w}" for w in settings["worlds"]), *(f"{w}-{a}" for w, a in runs))}
    need({str(p.relative_to(root)) for p in root.glob("*-*/*")} == names, "files")
    groups = defaultdict(list)
    for (n, seed, *more), own in sorted(rows.items()):
        groups[n, *more].append(dict(own, seed=seed))
    for name, expected, by in (("seeds.csv", rows, ("drawers", "seed", "world", "arm", "part")),
                               ("table.csv", {k: table_row([{a: b for a, b in r.items() if a != "seed"} for r in own]) for k, own in groups.items()}, ("drawers", "world", "arm", "part"))):
        filled(name, expected, by)
    ratio, most, out = settings["rule"]["ratio"], settings["rule"]["fresh_ratio"], {}
    for n in sizes:
        after = lambda world, arm, part="after": groups[n, world, arm, part]
        out[str(n)] = own = dict(early={w: early(after(w, "again"), after(w, "slower")) for w in at_change}, narrow=early(after("changed", "narrow"), after("changed", "slower")),
                                 keeps=keeps(after("usual", "again", "whole"), after("usual", "waiting", "whole"), ratio),
                                 fresh=fresh(after("changed", "again"), after("changed", "again-fresh"), most))
        own["works"] = own["early"]["changed"]["says"] == "yes" and own["keeps"]["yes"]
    out["works"] = all(out[str(n)]["works"] for n in sizes)
    pair.same(json.loads((root / "verdict.json").read_text()), out, "verdict")
    print(f"{len(keys)} streams, {sum(p[3] for p in parts)} items, {len(rows)} and {len(groups)} rows and the verdict: ok")


if __name__ == "__main__":
    main()
