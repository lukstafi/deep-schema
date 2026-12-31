"""Check the records, tables and verdict in runs/e2-shrink without study.py, tables.py or rule.py.

Make each stream again and compare its digests. Hold every command, checksum and digest against the
records, and read the copied starts from the saved events of the recorded learner. The rules must be
those of every commit that made a record. Hold the items, their looks and their errors against the
recorded runs, and rebuild every look from the stream. Then count, find the arrivals from the saved
errors, compute the tables, and the answers from the rules' words.

What the learners answered has no second learner here. That the program still answers every recorded
kind of command as before is for runs/recheck.py to say.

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

root, block, seeds = Path("runs/e2-shrink"), 10000, (20031, 20032, 20033)
search, constant = (runpy.run_path(f"runs/{name}/check.py") for name in ("e2-search", "e2-constant"))
figures, watched, numbers, words, geometric, middle, close, cause, generator, group, digest = (
    search[k] for k in ("figures", "watched", "numbers", "words", "geometric", "middle", "close", "cause", "generator", "group", "digest"))
need, judge, full = (constant[k] for k in ("need", "judge", "full"))
made, last = {n: 65536*n for n in (16, 64, 256)}, {n: 64000*n for n in (16, 64, 256)}
trial = {"none": [], "hold-50": ["shrink=hold:50"], "hold-100": ["shrink=hold:100"], "length-250": ["shrink=length:250"], "length-350": ["shrink=length:350"]}
kinds, fallback = ("hold", "length"), {"hold": 64, "length": 250}


def result(path):
    return json.loads(Path(path).read_text())["result"]


def recorded(n, seed, arm):
    return result(f"runs/e2-search/{n}-{seed}/first-half-waiting.json" if arm == "waiting" else f"runs/e2-constant/{n}-{seed}/{arm}.json")


def copied(seed):
    return sorted({e[0] for e in recorded(256, seed, "waiting")["growth"]["events"] if e[0] <= made[256]})


def then(commit, name):
    return subprocess.check_output(["git", "show", f"{commit}:{name}"])


def whole(path, command, rules=False):
    """A record with the right command, all its digests and its commit's rules."""
    own = search["whole"](path, command)
    need(own["inputs"] == digest([own["program"], command, own["sha256"]]), f"inputs of {path}")
    names = ["runs/e2-shrink/settings.json", "runs/e2-shrink/rule.py", "runs/e2-constant/rule.py", "runs/e2-search/rule.py"]
    for name in (*names, *(["runs/e2-shrink/rules.json"] if rules else [])):
        need(then(own["commit"], name) == Path(name).read_bytes(), f"{name} since {path}")
    return own


def items(r):
    """All that a learner did to its items."""
    return [r.get(k) for k in ("items", "growth", "removals", "silenced_by_host", "waiting_counters")] + [[b[0], b[7]] for b in (*r["blocks"], r["final"])]


def one(job):
    """Everything about one stream."""
    n, seed, numbered = job
    folder, end, size = root / f"{n}-{seed}", made[n], 2 if n == 256 else 1
    receipt = whole(folder / "stream.json", [generator, "--generate", str(n), "4", str(seed), str(full[n])])
    raw = subprocess.check_output(receipt["command"])
    old = json.loads(Path(f"runs/e2-centre/{n}-{seed}/stream.json").read_text())
    need({hashlib.sha256(raw).hexdigest()} == {receipt["sha256"], receipt["result"]["sha256"], old["sha256"]}, f"stream of {job}")
    part = raw[:size*(end + 1)]
    del raw
    sha, md5, data = hashlib.sha256(part).hexdigest(), hashlib.md5(part).hexdigest(), numbers(part, size)
    base, start = [*words(n, "first-half", "waiting")], [generator, str(n), "4", str(seed), str(end)]
    handed = ["heads=look" if w == "heads=restart" else w for w in search["centre"]["words"](n, "supplied", "centred")]
    asked = {}
    if n == 256:
        asked["restarted"] = [*base, "test=own-constant", "restarts=" + ",".join(map(str, copied(seed)))]
    if (folder / "trial-none.json").exists():
        asked |= {f"trial-{arm}": [*handed, *own] for arm, own in trial.items()}
    if numbered:
        asked |= {kind: [*base, "test=constant", f"shrink={kind}:{numbered[kind]}"] for kind in kinds}
    need({p.name for p in folder.iterdir()} == {"stream.json", *(f"{arm}.json" for arm in asked)}, f"files of {job}")
    runs, programs, looks, seen = {}, {receipt["program"]}, 0, {}
    for arm, own in asked.items():
        record = whole(folder / f"{arm}.json", [*start, *own], arm in kinds)
        r = runs[arm] = record["result"]
        need((record["sha256"], r["stream_digest"], r["head_updates"], r["failed"]) == (sha, md5, end, None), f"stream or end of {job} {arm}")
        programs.add(record["program"])
        for v in r["items"]:
            known = watched(data, n, v, "recorded" if arm.startswith("trial") else "waiting", seen)
            need({k: v.get(k) for k in known} == known, f"look of {v['host']} in {job} {arm}")
            looks += 1
    for arm, like in (("restarted", "own-constant"), ("hold", "constant"), ("length", "constant")):
        if arm in runs:
            need(items(runs[arm]) == items(recorded(n, seed, like)), f"items of {arm} in {job}")
    for arm in trial:
        if f"trial-{arm}" in runs:
            need(items(runs[f"trial-{arm}"]) == items(runs["trial-none"]), f"handed items of {arm} in {job}")
    starts = {}
    if n == 256:
        # No error may move before the first start that own-constant did not have itself.
        plain, theirs = recorded(n, seed, "own-constant"), set(copied(seed))
        own = {e[0] for e in plain["growth"]["events"]}
        first = min(theirs - own)
        a, b = ([v for v in r["blocks"] if v[0] + block <= first] for r in (plain, runs["restarted"]))
        need(a and a == b, f"errors before the first added start in {job}")
        need([v for v in plain["blocks"] if v[0] > first] != [v for v in runs["restarted"]["blocks"] if v[0] > first], f"no error moved after it in {job}")
        starts[(seed,)] = dict(own=len(own), copied=len(theirs), shared=len(own & theirs), all=len(own | theirs), last_own=max(own), last_copied=max(theirs))
    tried = {}
    for arm in trial:
        r = runs.pop(f"trial-{arm}", None)
        if r is not None:
            b = next(b for b in r["blocks"] if b[0] == last[n])
            fresh = search["fresh"]
            blocks = [b for b in r["blocks"] if b[0] + block <= end]
            pin = search["pins"][n]
            tried[n, seed, arm] = dict(T=fresh["arrives"](fresh["doubling"](blocks), pin), fine=fresh["arrives"](blocks, pin), check=last[n], check_D=b[1],
                                       **group(n, b[6]), D=r["final"][1], second_half=r["selection"], processor_seconds=r["processor_seconds"])
    for arm in (*(["own-constant"] if n == 256 else []), *(["constant"] if numbered else [])):
        runs[arm] = recorded(n, seed, arm)
    if n == 256 or numbered:
        runs["waiting"] = recorded(n, seed, "waiting")
    rows, curved = {}, {}
    for arm, r in runs.items():
        few = arm in ("own-constant", "restarted")
        weights = {} if arm == "waiting" else dict(test_initial=2*n*(4 if few else 14*n + 4))
        rows[n, arm, seed] = dict(figures(n, r, end), **weights)
        added, hold = copied(seed) if arm == "restarted" else [], numbered["hold"] if arm == "hold" else 0
        curved[n, arm, seed] = curve(n, r, added, hold, arm != "length")
    return rows, curved, tried, starts, programs, receipt["result"]["host"], looks


def curve(n, r, added, hold, told):
    """Errors at the checks, and the rates that a head was given by each since it had an item. The full
    rate of 0.1 lasts for `hold` labels for each item after a start."""
    ready, born = {}, sorted(e[0] for e in r["growth"]["events"])
    for v in r["items"]:
        c = cause(n, v["host"])
        if c is not None and c >= n//8 and v["looked"] is not None:
            ready[c] = min(v["looked"], ready.get(c, v["looked"]))
    starts, out = sorted({0, *born, *added}), {}
    for b in r["blocks"]:
        at = b[0]
        if at + block > made[n]:
            continue
        sums = []
        for since in ready.values():
            total = 0.
            for i, start in enumerate(starts):
                a, z = max(since, start), min(at, starts[i + 1] if i + 1 < len(starts) else at)
                if since < at and a < z:
                    # The rate is full up to the turn and shrinks from there.
                    turn = start + 2*n*hold*sum(t <= start for t in born)
                    total += .1*max(0, min(z, turn) - a)/(2*n)
                    total += 100*(log(1000 + max(0, z - turn)/(2*n)) - log(1000 + max(0, a - turn)/(2*n)))
            if since < at:
                sums.append(total)
        out[at] = dict(D=b[1], **group(n, b[6]), rates=mean(sums) if sums and told else None)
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


def answer(ratios):
    """The rule for the step alone from its words."""
    figure = (ratios[0]*ratios[1]*ratios[2])**(1/3)
    return dict(figure=figure, says="holds" if figure <= 1.1 else "wrong or small" if figure > 1.28 else "half", ratios=ratios)


def number(kind, tried):
    """The choice of a number from its words."""
    out = {}
    for arm in trial:
        if not arm.startswith(kind):
            continue
        fails = []
        for n in (16, 64):
            new, old = ([tried[n, seed, a] for seed in seeds] for a in (arm, "none"))
            beside = judge(n, *([dict(r, not_ready=0, coin_items=0, wrongly_removed=0, copies_made=0) for r in own] for own in (new, old)))
            fails += [f"{n} {k}" for k in beside["fails"]]
        out[arm.split("-")[1]] = dict(fails=fails, error=geometric(*([tried[256, seed, a] for seed in seeds] for a in (arm, "none")), "check_D"))
    fit = sorted((v["error"], int(c)) for c, v in out.items() if not v["fails"])
    return dict(number=fit[0][1] if fit else fallback[kind], arms=out)


def verdict(by, tried, numbered):
    theirs, own = ([by[256, arm, seed]["check_D"] for seed in seeds] for arm in ("waiting", "restarted"))
    out = dict(cause=answer([a/b for a, b in zip(own, theirs)]), numbers=None, forms=None, choice=None)
    if tried:
        out["numbers"] = {kind: number(kind, tried) for kind in kinds}
        if numbered:
            need({kind: v["number"] for kind, v in out["numbers"].items()} == numbered, "numbers in rules.json")
    if numbered:
        rows = {arm: {n: [by[n, arm, seed] for seed in seeds] for n in made} for arm in ("waiting", *kinds)}
        out["forms"] = {}
        for kind in kinds:
            sizes = {str(n): judge(n, rows[kind][n], rows["waiting"][n]) for n in made}
            out["forms"][kind] = dict(yes=all(v["yes"] for v in sizes.values()), **sizes)
        passed = [kind for kind in kinds if out["forms"][kind]["yes"]]
        out["choice"] = passed[0] if passed else None
        if len(passed) == 2:
            x, y = (middle([r["fine"] for r in rows[kind][256]]) for kind in kinds)
            out["choice"] = ("hold" if x < y else "length") if x != y else "length" if geometric(rows["length"][256], rows["hold"][256], "check_D") < 1 else "hold"
    return out


def main():
    rules = root / "rules.json"
    folders = sorted((tuple(map(int, p.name.split("-"))) for p in root.glob("[0-9]*-*")), reverse=True)
    numbered = None
    if any((root / f"{n}-{seed}/{kind}.json").exists() for n, seed in folders for kind in kinds):
        forms = json.loads(rules.read_text())["forms"]
        numbered = {kind: int(forms[kind]["words"][0].split(":")[1]) for kind in kinds}
    by, curved, tried, starts, programs, hosts, looks = {}, {}, {}, {}, set(), set(), 0
    with ProcessPoolExecutor(max_workers=3) as pool:
        for rows, own, handed, begun, made_by, host, count in pool.map(one, [(*key, numbered) for key in folders]):
            by.update(rows)
            curved.update(own)
            tried.update(handed)
            starts.update(begun)
            programs |= made_by
            hosts.add(host)
            looks += count
    said = verdict(by, tried, numbered)
    need(set(folders) == {(n, seed) for n in (made if said["cause"]["says"] == "holds" else (256,)) for seed in seeds}, "streams")
    need(said["cause"]["says"] != "holds" or tried and numbered, "the explanation holds, so the trial and the rules are owed")
    need(said["cause"]["says"] == "holds" or not (tried or numbered), "the study had to end after the step alone")
    need(len(programs) == 1, "one program for all records")
    need(len(hosts) == 1, "one machine for all records")
    table("seeds", ("drawers", "seed", "source", "form", "pulls"), {(n, seed, "first-half", arm, made[n]): row for (n, arm, seed), row in by.items()})
    table("starts", ("seed",), starts)
    if tried:
        table("trial", ("drawers", "seed", "arm"), tried)
    means = {}
    for n, arm in {key[:2] for key in curved}:
        runs = [curved[n, arm, seed] for seed in seeds]
        for at in runs[0]:
            own = [r[at] for r in runs]
            means[n, arm, at] = dict(streams=3, **{k: None if None in [v[k] for v in own] else mean(v[k] for v in own) for k in own[0]})
    table("curves", ("drawers", "form", "check"), means)
    need(close(json.loads((root / "verdict.json").read_text()), json.loads(json.dumps(said))), "verdict")
    print(f"{len(folders)} streams, {len(by)} rows, {len(tried)} runs of the trial, {len(means)} checks, {looks} looks, the tables and the verdict agree, program {programs.pop()}")


if __name__ == "__main__":
    main()
