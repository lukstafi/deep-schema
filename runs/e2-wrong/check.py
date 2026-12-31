"""Check the records and tables of runs/e2-wrong without its study.py and tables.py.

Make every stream again and compare its digest. Replay the life of every item of every run by the
rules in runs/e2-change/check.py, which rebuilds each look from the stream. The planted pull is
added to one first look only, and whether a later look finds it out comes from the stream. A run
with a mistake must have the admissions and removals of the run without it up to the look that
errs, and the two arms the same ones up to the first item that goes by its own look.

An item that errs and goes must go at the end of its next 1,024 labels, and there the planted pull
must fail and every other pull that it chose pass. So its own mistake is what it goes by.

Draw the cases again from the runs without a mistake. Work out every column of cases.csv and
table.csv again, and count the wrong pulls of natural.csv and rates.json again.

Boundary: errors are what the runs printed. The full output is known by its checksum alone, which
only a rerun can compare. Reads fixed records and writes nothing. Runs only the generator built in
this checkout, for up to four streams at once.
"""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import csv
import hashlib
import importlib.util
import json
from math import exp, inf, isclose, log
from pathlib import Path
import subprocess

spec = importlib.util.spec_from_file_location("change_check", "runs/e2-change/check.py")
change = importlib.util.module_from_spec(spec)
spec.loader.exec_module(change)
root = Path("runs/e2-wrong")
settings = json.loads((root / "settings.json").read_text())
exe, usual, labels = "_build/default/bin/e2.exe", 65536, 1024


def need(ok, what):
    if not ok:
        raise ValueError(f"MISMATCH {what}")


def cause(n, handle):
    """A cause by its kind and number, or None for a coin."""
    drawer = handle // 2
    return ("convention", drawer // 4) if drawer < n//2 else ("sticking", drawer - n//2) if drawer < 3*n//4 else None


def column(n, c):
    return c[1] if c[0] == "convention" else n//8 + c[1]


class Erring:
    """The looks of a stream when some items choose one more pull at the first of theirs."""

    def __init__(self, pulls, wrong):
        self.pulls, self.wrong = pulls, {(host, born): pull for host, born, pull, _ in wrong}

    def looks(self, host, born):
        at, chosen, stale = self.pulls.looks(host, born)
        extra = self.wrong.get((host, born))
        if extra is None:
            return at, chosen, stale
        need(extra not in chosen and at is not None, "a wrong pull that was chosen anyway")
        own = self.pulls.of(host, at)
        for i in range(0, len(own) - labels + 1, labels):
            if stale is not None and own[i+labels-1] >= stale:
                break
            if not all(self.pulls.passes(own[i:i+labels], [extra])):
                stale = own[i+labels-1]
                break
        return at, [*chosen, extra], stale


def found_out(pulls, wrong, gone):
    """Whether an item that erred went at its next look, and by the planted pull alone."""
    host, born, pull, at = wrong
    own = pulls.of(host, at)[:labels]
    return len(own) == labels and own[-1] == gone and [*pulls.passes(own, [pull])] == [False] and all(pulls.passes(own, pulls.looks(host, born)[1]))


def steps(r, end):
    """Admissions and removals up to a step."""
    return [e for e in r["growth"]["events"] if e[0] < end], [e for e in r["removals"] if e[0] < end]


def words(n, arm):
    return [*settings["commands"][str(n)].split(), *(["stale=remove"] if arm == "weeded" else [])]


def area(blocks, value):
    total = sum((b[0] - a[0])*(value(a) + value(b)) for a, b in zip(blocks, blocks[1:]))
    return total/2/(blocks[-1][0] - blocks[0][0])


def line(r):
    return [*r["blocks"], *([r["final"]] if r["final"][0] != r["blocks"][-1][0] else [])]


def drawn(n, seed, name, plain):
    """The mistakes that can matter with their groups, and the runs that the settings ask for."""
    items = sorted(plain["items"], key=lambda v: v["looked"])
    lives = change.lives(plain)
    can = {}
    for i, v in enumerate(items):
        for w in items[i+1:]:
            for pull in w["true"]:
                there = any(x["host"] == pull and x["born"] <= v["looked"] < (x["gone"] or inf) for x in lives)
                can[v["host"], pull] = f"{cause(n, pull)[0]} " + ("other" if pull != w["host"] else f"serving {'watched' if there else 'free'}")
    key = lambda *names: hashlib.sha256(" ".join(map(str, (n, seed, *names))).encode()).hexdigest()
    if name == "replayed":
        ask = {k for k, g in can.items() if "serving" in g}
    elif n == 16:
        ask = set(can)
    else:
        ask = {k for g, count in settings["draw"]["development 64"].items() for k in sorted((k for k in can if can[k] == g), key=lambda k: key(*k))[:count]}
    both = [(key(a["host"], b["host"], p), ((a["host"], p), (b["host"], q))) for a, b in zip(items, items[1:]) for w in items
            if b["born"] <= a["looked"] and w["born"] > b["looked"] and len(w["true"]) == 2 for p, q in (w["true"], w["true"][::-1])]
    return can, {(k,) for k in ask} | ({min(both)[1]} if name == "development" else set())


def expected(n, seed, name, arm, r, plain, can, look=None):
    """A row of cases.csv. look tells when an item that is gone first looked."""
    wrong = r["wrong"]
    last = wrong[-1]
    c = cause(n, last[2])
    base = next(v for v in plain["items"] if cause(n, v["host"]) == c)
    ends = {(host, born): at for at, host, born, by in r["removals"] if by is None}
    seen = [(v["looked"], v["host"], v["born"]) for v in r["items"] if v["looked"] is not None]
    alive = {cause(n, host) for _, host, _ in seen}
    on_purpose = {(host, born): at for host, born, _, at in wrong}
    seen += [(on_purpose[k] if k in on_purpose else look(*k), *k) for k in ends]
    own = sorted(v for v in seen if cause(n, v[1]) == c)
    first = own[0] if own else None
    everything = {cause(n, v["host"]) for v in plain["items"]}
    out = dict(drawers=n, seed=seed, set=name, arm=arm, case=can[wrong[0][0], wrong[0][2]] if len(wrong) == 1 else "two", kind=c[0],
               erring=" ".join(str(w[0]) for w in wrong), at=last[3], pull=" ".join(str(w[2]) for w in wrong), lost=c not in alive,
               others_lost=len(everything - alive - {c}), item_without=base["host"], ready_without=base["looked"])
    if first:
        out.update(item=first[1], ready=first[0], wait=first[0] - base["looked"],
                   by="named" if first[1] in [w[2] for w in wrong] else "same" if first[1] == base["host"] else "another")
    out.update(removed_there=sum((e[0], e[1]) == (w[3], w[2]) and e[3] is not None for w in wrong for e in r["removals"]),
               silenced=sum(r["silenced_by_host"][w[2]] for w in wrong), went=len(ends.keys() & on_purpose), others_went=len(ends.keys() - on_purpose))
    if len(wrong) == 1 and wrong[0][:2] in [list(k) for k in ends]:
        gone, mine = ends[wrong[0][0], wrong[0][1]], cause(n, wrong[0][0])
        # Every look and every end, in order of time, with how many items have looked by then.
        turns = sorted([(v[0], 1) for v in seen if cause(n, v[1]) == mine] + [(at, -1) for k, at in ends.items() if cause(n, k[0]) == mine])
        count, idle, last = 0, 0, None
        for at, more in turns:
            if count == 0 and last is not None and at > gone:
                idle += at - max(last, gone)
            count, last = count + more, at
        out.update(went_after=gone - wrong[0][3], gap=idle if count else None)
    a, b = line(r), line(plain)
    errs = column(n, cause(n, wrong[0][0]))
    out.update(mean_error=area(a, lambda x: x[1]), mean_ratio=area(a, lambda x: x[1])/area(b, lambda x: x[1]), end_ratio=r["final"][1]/plain["final"][1],
               arrival=r["fine"], arrival_without=plain["fine"], named_error=area(a, lambda x: x[2][-1]) - area(b, lambda x: x[2][column(n, c)]),
               erring_error=area(a, lambda x: x[2][0]) - area(b, lambda x: x[2][errs]))
    return out


def one(key):
    """Hold the runs of one stream against it. Return its expected rows and how many mistakes can matter."""
    n, seed, name = key
    folder = root / f"{n}-{seed}"
    made = json.loads((folder / "stream.json").read_text())
    own = [exe, "--generate", str(n), "4", str(seed), str(usual*n)]
    need(made["command"] == own, f"generator of {folder}")
    data = subprocess.check_output(own)
    need(made["sha256"] == hashlib.sha256(data).hexdigest(), f"stream {folder}")
    md5, pulls = hashlib.md5(data).hexdigest(), change.Pulls(n, data)
    runs = {}
    for path in sorted(folder.glob("*.json")):
        if path.name == "stream.json":
            continue
        arm, record = path.name.split("-")[0], json.loads(path.read_text())
        r = record["result"]
        wrong = r.get("wrong", [])
        asked = [exe, str(n), "4", str(seed), str(usual*n), *words(n, arm)] + ([] if not wrong else [
            "wrong=" + ",".join(f"{h}@{b}:{p}" for h, b, p, _ in wrong)])
        need(record["command"] == asked and record["sha256"] == made["sha256"] and record["program"] == made["program"] and
             r["stream_digest"] == md5 and r["failed"] is None, f"command or stream of {path}")
        need(all(at == pulls.looks(h, b)[0] for h, b, _, at in wrong), f"step of a mistake in {path}")
        gone = {(h, b): at for at, h, b, by in r["removals"] if by is None}
        need(all(found_out(pulls, w, gone.get((w[0], w[1]))) for w in wrong if arm == "weeded"), f"an item that goes by its mistake at its next look in {path}")
        change.lawful(r, Erring(pulls, wrong), True, arm == "weeded")
        for v in r["items"]:
            need(v["true"] == [a for a in range(2*n) if cause(n, a) == cause(n, v["host"])], f"layout in {path}")
            need(v["looked"] == pulls.looks(v["host"], v["born"])[0], f"look in {path}")
            if v["looked"] is not None:
                extra = [p for h, b, p, _ in wrong if (h, b) == (v["host"], v["born"])]
                need(v["selected"] == sorted(pulls.looks(v["host"], v["born"])[1] + extra), f"choice in {path}")
        runs[arm, tuple((h, p) for h, _, p, _ in wrong)] = r
    plain = {arm: runs[arm, ()] for arm in settings["arms"]}
    can, ask = drawn(n, seed, name, plain["kept"])
    need(set(runs) == {(arm, case) for arm in settings["arms"] for case in ask | {()}}, f"cases of {folder}")
    rows = []
    for (arm, case), r in runs.items():
        first = min((at for at, _, _, by in runs["weeded", case]["removals"] if by is None), default=inf)
        need(steps(runs["kept", case], first) == steps(runs["weeded", case], first), f"the two arms before an item goes {n} {seed} {case}")
        if case:
            need(steps(r, r["wrong"][0][3]) == steps(plain[arm], r["wrong"][0][3]), f"a run before its mistake {n} {seed} {case}")
            rows.append(expected(n, seed, name, arm, r, plain[arm], can, lambda h, b: pulls.looks(h, b)[0]))
    return rows, Counter((n, name, g) for g in can.values())


def same(text, value):
    if value is None:
        return text == ""
    if isinstance(value, float) and value not in (inf, -inf):
        return text != "" and isclose(float(text), value, rel_tol=1e-9, abs_tol=1e-12)
    return text == str(value)


def compare(name, rows, keys):
    with open(root / name) as f:
        table = {tuple(r[k] for k in keys): r for r in csv.DictReader(f)}
    need(set(table) == {tuple(str(r[k]) for k in keys) for r in rows} and len(table) == len(rows), f"rows of {name}")
    for r in rows:
        own = table[tuple(str(r[k]) for k in keys)]
        for k in own:
            need(same(own[k], r.get(k)), f"{k} of {name} at {[r[x] for x in keys]}: {own[k]}, not {r.get(k)}")
        need(set(r) <= set(own), f"columns of {name}")


def totals(rows, can):
    groups, out = defaultdict(list), []
    for r in rows:
        groups[r["drawers"], r["set"], r["arm"], r["case"]].append(r)
    for (n, name, arm, case), own in groups.items():
        t = dict(drawers=n, set=name, arm=arm, case=case, possible=can.get((n, name, case)), planted=len(own))
        for k in ("lost", "others_lost", "removed_there", "went", "others_went"):
            t[k] = sum(r[k] for r in own)
        for k in ("wait", "gap"):
            values = sorted(inf if r.get(k) is None else r[k] for r in own if k == "wait" or "gap" in r)
            if values:
                m = len(values)
                for stat, v in (("least", values[0]), ("median", (values[(m-1)//2] + values[m//2])/2 if m % 2 == 0 else values[m//2]), ("most", values[-1])):
                    t[f"{k}_{stat}"] = None if v == inf else v
        for k in ("named", "same", "another"):
            t[f"by_{k}"] = [r.get("by") for r in own].count(k)
        for k in ("mean_ratio", "end_ratio"):
            t[k] = exp(sum(log(r[k]) for r in own)/len(own))
        t["mean_ratio_most"] = max(r["mean_ratio"] for r in own)
        times = [(r["arrival"] or inf, r["arrival_without"] or inf) for r in own]
        t.update(arrived=sum(a < inf for a, _ in times), later=sum(a > b for a, b in times), sooner=sum(b > a for a, b in times))
        out.append(t)
    return out


def chance(rows, can):
    """natural.csv and rates.json from the items of the same studies, counted a second way."""
    seen = set()
    for name in settings["rates"]:
        for path in Path("runs", name).glob("**/*.json"):
            text = path.read_text()
            if '"look=1024"' not in text or '"group=evidence:0.001:A/8"' not in text or '"change=' in text:
                continue
            record = json.loads(text)
            own = record["command"]
            if own[2] == "4" and "items" in record["result"]:
                seen |= {(int(own[1]), int(own[3]), v["host"], v["looked"], *(p for p in v["selected"] if cause(int(own[1]), p) != cause(int(own[1]), v["host"])))
                         for v in record["result"]["items"] if v["looked"] is not None and cause(int(own[1]), v["host"])}
    kind = lambda n, a: (cause(n, a) or ("coin",))[0]
    wrong = [dict(drawers=n, seed=seed, host=h, looked=at, pull=p, kind=kind(n, h), named=kind(n, p)) for n, seed, h, at, *own in seen for p in own]
    compare("natural.csv", wrong, ("drawers", "seed", "host", "looked", "pull"))
    saved = json.loads((root / "rates.json").read_text())
    need(set(saved) == {str(v[0]) for v in seen}, "sizes of rates.json")
    for key, own in saved.items():
        n = int(key)
        looks = [v for v in seen if v[0] == n]
        other = {"convention": 2*n - 8, "sticking": 2*n - 2}
        rate = sum(len(v) - 4 for v in looks)/sum(other[kind(n, v[2])] for v in looks)
        want = dict(looks=len(looks), wrong=sum(len(v) - 4 for v in looks), most_in_one_look=max(len(v) - 4 for v in looks), rate=rate,
                    two=n/4*((3*n/8 - 1)*rate)**2)
        if n in (16, 64):
            streams = len({r["seed"] for r in rows if r["drawers"] == n})
            want.update(streams=streams, foreign=streams*(n//8*other["convention"] + n//4*other["sticking"]),
                        possible=sum(v for k, v in can.items() if k[0] == n), serving=sum(v for k, v in can.items() if k[0] == n and "serving" in k[2]))
        need(set(own) == set(want) and all(isclose(own[k], want[k], rel_tol=1e-9) for k in want), f"rates at {n}")


def costs():
    """costs.csv from the repeated runs, each of which must be the run of the series."""
    groups = defaultdict(list)
    for path in sorted((root / "costs").glob("*/*.json")):
        record, old = (json.loads(p.read_text()) for p in (path, root / path.parent.name / path.name))
        r = record["result"]
        need(record["command"] == old["command"] and record["sha256"] == old["sha256"] and r["whole"] == old["result"]["whole"], f"repeated run {path}")
        need(isclose(r["steps_per_second"], r["head_updates"]/r["processor_seconds"], rel_tol=1e-9) and r["head_updates"] == int(record["command"][4]), f"throughput of {path}")
        need(r["head_weights"] == (1 + len(r["items"]))*2*int(record["command"][1]), f"weights of {path}")
        groups[int(record["command"][1]), path.name.split("-")[0], "wrong" in r].append((path, r))
    plain = {p for (_, _, wrong), own in groups.items() if not wrong for p, _ in own}
    need({(p.parent.name, p.name) for p in plain} == {(p.parent.name, p.name) for p in root.glob("[0-9]*/*-plain.json")}, "repeated runs without a mistake")
    rows = []
    for (n, arm, wrong), own in groups.items():
        fields = [k for k, v in own[0][1].items() if isinstance(v, (int, float)) and k not in ("T", "fine", "selection")]
        row = dict(drawers=n, arm=arm, mistake=wrong, runs=len(own), **{k: sum(r[k] for _, r in own)/len(own) for k in fields})
        rows.append(dict(row, peak_heap_most=max(r["peak_heap_bytes"] for _, r in own)))
    compare("costs.csv", rows, ("drawers", "arm", "mistake"))
    return sum(r["runs"] for r in rows)


def main():
    keys = [(n, seed, name) for n in (64, 16) for name in settings["streams"][str(n)] for seed in settings["seeds"][name]]
    for commit in {json.loads(p.read_text())["commit"] for p in root.glob("**/[0-9]*/*.json")}:
        need(subprocess.check_output(["git", "show", f"{commit}:{root}/settings.json"]) == (root / "settings.json").read_bytes(), f"settings at {commit}")
    need({p.name for p in root.iterdir() if p.is_dir() and p.name not in ("costs", "__pycache__")} == {f"{n}-{seed}" for n, seed, _ in keys}, "streams")
    rows, can = [], Counter()
    with ProcessPoolExecutor(4) as pool:
        for own, count in pool.map(one, keys):
            rows += own
            can += count
    compare("cases.csv", rows, ("drawers", "seed", "arm", "erring", "pull"))
    compare("table.csv", totals(rows, can), ("drawers", "set", "arm", "case"))
    chance(rows, can)
    print(f"{len(rows)} runs with a mistake on {len(keys)} streams, their tables and rates agree, and {costs()} repeated runs")


if __name__ == "__main__":
    main()
