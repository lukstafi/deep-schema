"""Check the records, tables and verdict in runs/e2-constant without study.py, tables.py or rule.py.

Make each stream again and compare its digests. Hold every command, checksum and digest against the
records. The settings and the rule must be those of every commit that made one. Up to the pull at which the runs of runs/e2-wait stopped, a run must have the items and
the errors that the same form had there, on another machine. The first item of each convention must
come at the same pull with and without a constant. Count items, copies, causes and times from the
saved events, find the arrivals from the saved errors, and rebuild every item's look from the
stream. Then compute both tables, and the verdict from the rule's words.

What the learners answered has no second learner here. Each receipt of a replay says that the
recorded learner gave the same result on this machine, and is held against its record.

Reads fixed records and writes nothing. Runs only the generator built in this checkout.
"""
from concurrent.futures import ProcessPoolExecutor
import csv
import hashlib
import json
from math import isclose, log
from pathlib import Path
import runpy
from statistics import mean
import subprocess

root, block, seeds = Path("runs/e2-constant"), 10000, (20031, 20032, 20033)
search = runpy.run_path("runs/e2-search/check.py")
figures, watched, numbers, words, geometric, middle, close, cause, generator, group, digest = (
    search[k] for k in ("figures", "watched", "numbers", "words", "geometric", "middle", "close", "cause", "generator", "group", "digest"))
full, made = {16: 1048576, 64: 4194304, 256: 67108864}, {n: 65536*n for n in (16, 64, 256)}
forms, waited = {"constant": 14, "own-constant": 0}, {64: 1048576, 256: 4194304}


def need(yes, what):
    if not yes:
        raise ValueError(f"MISMATCH {what}")


def whole(path, command):
    """A record or receipt of this study with the right command, all its digests and its commit's rule."""
    own = search["whole"](path, command)
    need(own["inputs"] == digest([own["program"], command, own["sha256"]]), f"inputs of {path}")
    for name in ("settings.json", "rule.py"):
        then = subprocess.check_output(["git", "show", f"{own['commit']}:{root/name}"])
        need(then == (root/name).read_bytes(), f"{name} since {path}")
    return own


def recorded(n, seed):
    return Path(f"runs/e2-search/{n}-{seed}/first-half-waiting.json")


def first(own, end):
    """The items and the errors up to a pull."""
    return [[e for e in own["growth"]["events"] if e[0] <= end], *([b for b in own[k] if b[0] + block <= end] for k in ("blocks", "after"))]


def one(job):
    """Everything about one stream."""
    n, seed = job
    folder, end, size = root / f"{n}-{seed}", made[n], 2 if n == 256 else 1
    receipt = whole(folder / "stream.json", [generator, "--generate", str(n), "4", str(seed), str(full[n])])
    raw = subprocess.check_output(receipt["command"])
    old = json.loads(Path(f"runs/e2-centre/{n}-{seed}/stream.json").read_text())
    need({hashlib.sha256(raw).hexdigest()} == {receipt["sha256"], receipt["result"]["sha256"], old["sha256"]}, f"stream of {job}")
    part = raw[:size*(end + 1)]
    del raw
    sha, md5, data = hashlib.sha256(part).hexdigest(), hashlib.md5(part).hexdigest(), numbers(part, size)
    rows, runs, programs, hosts, looks = {}, {}, {receipt["program"]}, {receipt["result"]["host"]}, 0
    seen = {}
    names = {"stream.json", *(f"{form}.json" for form in forms)}
    need({p.name for p in folder.iterdir()} == names, f"files of {job}")
    for form, inputs in forms.items():
        own = whole(folder / f"{form}.json", [generator, str(n), "4", str(seed), str(end), *words(n, "first-half", "waiting"), f"test={form}"])
        r = own["result"]
        need((own["sha256"], r["stream_digest"], r["head_updates"], r["failed"]) == (sha, md5, end, None), f"stream or end of {job} {form}")
        if n in waited:
            before = json.loads(Path(f"runs/e2-wait/{n}-{seed}/{form}.json").read_text())["result"]
            need(first(r, waited[n]) == first(before, waited[n]), f"the shorter run of {job} {form}")
        for v in r["items"]:
            known = watched(data, n, v, "waiting", seen)
            need({k: v.get(k) for k in known} == known, f"look of {v['host']} in {job} {form}")
            looks += 1
        # Two fits for each handle: one on the items, and one on its own inputs and the constant.
        weights = 2*n*(n*inputs + 3 + 1)
        rows[n, form, seed], runs[form] = dict(figures(n, r, end), test_initial=weights), r
        programs.add(own["program"])
    runs["waiting"] = json.loads(recorded(n, seed).read_text())["result"]
    rows[n, "waiting", seed] = figures(n, runs["waiting"], end)
    runs["handed"] = json.loads(Path(f"runs/e2-centre/{n}-{seed}/supplied-centred.json").read_text())["result"]
    conventions = [{c: at for at, host, *_ in reversed(r["growth"]["events"]) if (c := cause(n, host)) is not None and c < n//8}
                   for form, r in runs.items() if form != "handed"]
    need(len(conventions[0]) == n//8 and all(own == conventions[0] for own in conventions), f"times of the conventions of {job}")
    # A convention may have the item at another of its handles, though.
    there = {(at, host) for at, host, *_ in runs["waiting"]["growth"]["events"] if host < n}
    same = {form: len(there & {(at, host) for at, host, *_ in runs[form]["growth"]["events"]}) for form in forms}
    if n < 256:
        kept = whole(root / "replay" / f"{n}-{seed}.json", [generator, str(n), "4", str(seed), str(end), *words(n, "first-half", "waiting")])
        need(kept["sha256"] == sha, f"stream of the replay of {job}")
        plain = {k: v for k, v in runs["waiting"].items() if k not in search["volatile"]}
        need((kept["result"]["repeats"], kept["result"]["plain"]) == (str(recorded(n, seed)), digest(plain)), f"replay of {job}")
        programs.add(kept["program"])
        hosts.add(kept["result"]["host"])
    return rows, {(n, form, seed): curve(n, r) for form, r in runs.items()}, programs, hosts, looks, same


def curve(n, r):
    """Errors at the checks, and the learning rates that a head was given by each since it had an item."""
    ready, starts, out = {}, {0} | {e[0] for e in r["growth"]["events"]}, {}
    for v in r["items"]:
        c = cause(n, v["host"])
        if c is not None and c >= n//8 and v["looked"] is not None:
            ready[c] = min(v["looked"], ready.get(c, v["looked"]))
    for b in r["blocks"]:
        at = b[0]
        if at + block > made[n]:
            continue
        # Cut the time from the item on wherever the step starts again.
        learned = []
        for since in ready.values():
            if since < at:
                start, now, total = max(s for s in starts if s <= since), since, 0.
                for cut in [*sorted(s for s in starts if since < s < at), at]:
                    total += 100*(log(1 + (cut - start)/(2000*n)) - log(1 + (now - start)/(2000*n)))
                    start = now = cut
                learned.append(total)
        out[at] = dict(D=b[1], **group(n, b[6]), rates=mean(learned) if learned else None)
    return out


def table(name, keys, expected):
    with (root / f"{name}.csv").open(newline="") as f:
        rows = list(csv.DictReader(f))
    by = {tuple(row[k] for k in keys): row for row in rows}
    need(len(by) == len(rows) and set(by) == {tuple(map(str, k)) for k in expected}, f"rows of {name}.csv")
    for key, own in expected.items():
        row = by[tuple(map(str, key))]
        need(set(row) == {*keys, *own}, f"columns of {name}.csv")
        for k, v in own.items():
            need(row[k] == "" if v is None else row[k] != "" and isclose(v, float(row[k]), rel_tol=1e-9), f"{k} of {name}.csv, {key}")


def judge(n, new, old):
    """The rule from its words, for three streams."""
    out, fails = {}, []
    for k in ("not_ready", "coin_items", "wrongly_removed"):
        out[k] = sum(r[k] for r in new)
        fails += [k] if out[k] else []
    out["copies_made"] = [sum(r["copies_made"] for r in rows) for rows in (new, old)]
    fails += ["copies_made"] if out["copies_made"][0] > out["copies_made"][1] else []
    for grid in ("T", "fine"):
        (a, b), (x, y) = ([sum(r[grid] is not None for r in rows) for rows in (new, old)], [middle([r[grid] for r in rows]) for rows in (new, old)])
        out[grid] = dict(arrive=[a, b], median=[x, y])
        late = float("inf")
        mine, theirs = (late if t is None else t for t in (x, y))
        fails += [grid] if a < b or mine > theirs else []
        fails += ["sooner"] if (n, grid) == (256, "fine") and not mine < theirs else []
    for k in ("check_D",) if n == 256 else ("D", "second_half"):
        out[k] = geometric(new, old, k)
        fails += [k] if out[k] > 1.1 else []
    return dict(yes=not fails, fails=fails, **out)


def verdict(by):
    own = {form: {n: [by[n, form, seed] for seed in seeds] for n in made} for form in (*forms, "waiting")}
    out = {}
    for form in forms:
        sizes = {str(n): judge(n, own[form][n], own["waiting"][n]) for n in made}
        out[form] = dict(yes=all(v["yes"] for v in sizes.values()), **sizes)
    passed = [form for form in forms if out[form]["yes"]]
    choice = passed[0] if passed else None
    if len(passed) == 2:
        beside = judge(256, own["own-constant"][256], own["constant"][256])
        errors = [judge(n, own["own-constant"][n], own["constant"][n])["fails"] for n in made]
        worse = any({"D", "second_half", "check_D"} & set(fails) for fails in errors)
        x, y = beside["fine"]["median"]
        choice = "constant" if worse or x > y else "own-constant"
    return dict(forms=out, choice=choice)


def main():
    keys = [(n, seed) for n in reversed(made) for seed in seeds]
    need({p.name for p in (root / "replay").iterdir()} == {f"{n}-{seed}.json" for n, seed in keys if n < 256}, "replays")
    by, curved, programs, hosts, looks, same = {}, {}, set(), set(), 0, []
    with ProcessPoolExecutor(max_workers=3) as pool:
        for rows, own, made_by, ran_on, count, at_once in pool.map(one, keys):
            by.update(rows)
            curved.update(own)
            programs |= made_by
            hosts |= ran_on
            looks += count
            same.append(at_once)
    need(len(programs) == 1, "one program for all records")
    need(len(hosts) == 1, "one machine for all records")
    table("seeds", ("drawers", "seed", "source", "form", "pulls"), {(n, seed, "first-half", form, made[n]): row for (n, form, seed), row in by.items()})
    means = {}
    for n, form in {key[:2] for key in curved}:
        runs = [curved[n, form, seed] for seed in seeds]
        for at in runs[0]:
            own = [r[at] for r in runs]
            means[n, form, at] = dict(streams=3, **{k: None if None in [v[k] for v in own] else mean(v[k] for v in own) for k in own[0]})
    table("curves", ("drawers", "form", "check"), means)
    need(close(json.loads((root / "verdict.json").read_text()), json.loads(json.dumps(verdict(by)))), "verdict")
    print("conventions with the item at the same handle as without a constant, of n/8:", dict(zip(keys, same)))
    print(f"{len(keys)} streams, {len(by)} rows, {len(means)} checks, {looks} looks, both tables and the verdict agree, program {programs.pop()}")


if __name__ == "__main__":
    main()
