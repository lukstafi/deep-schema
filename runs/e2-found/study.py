"""Items the learner finds itself, beside supplied ones, at 16 and 64 drawers. Read
structured settings, the E2 pins, JSON records and packed pairs. In an exclusive checkout
write fixed paths in runs/e2-found only. Create missing directories and files, accept real
directories and replace single-link regular files. Refuse links, FIFOs, devices and other
kinds. No path arguments or descriptor paths. Keep inputs and records unedited. Resume
regenerates streams and repeats incomplete or mismatched jobs. Read tables only after full
success.

To run the arms with one more setting of bin/e2.ml, add an entry to arms().
"""
import argparse
import importlib.util
import json
from pathlib import Path
import runpy
from statistics import mean
import subprocess

spec = importlib.util.spec_from_file_location("climb", "runs/e2-climb/study.py")
climb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(climb)
e2 = climb.e2
directory, save, git, digest = (e2[k] for k in ("directory", "save", "git", "digest"))
# The late climb's runner serves here with this study's folder. Its records have other blocks.
root = climb.root = directory(Path("runs/e2-found"))
climb.supplied = dict(climb.supplied, validate=lambda *_: None)
layout = runpy.run_path("runs/e2/tables.py")
settings = json.loads((root / "settings.json").read_text())
report = {int(n): seeds for n, seeds in settings["report"].items()}
fit = json.loads(Path("runs/e2-climb/selection.json").read_text())["fit"]["parameters"]
rule = json.loads(Path("runs/e2-grouping/selection.json").read_text())["winner"]
kinds = ("convention", "sticking", "coin")
states = ("missing", "watching", "wrong", "inaccurate", "unread", "read")


def check_seeds(pilot, report):
    if (list(pilot) != [20031, 20032, 20033]
            or report != {64: list(range(20141, 20151)), 16: list(range(20151, 20161))}):
        raise ValueError("MISMATCH seed separation")


def arm(n, seed, source, cap, *extra, old=False):
    """One learner's command. The mode matters to the creation test alone."""
    head, item = e2["config"]["selected"][str(n)]["schedule"]
    step = e2["config"]["selected"][str(n)]["item"] if old else 0.1
    mode = "parallel" if source.startswith("residual") else "fixed"
    update = ["update=pairs"] if old else [
        "update=squares:{}:{}".format(*fit), f"group={rule}", f"look={settings['look']}"]
    return list(map(str, [e2["exe"], n, 4, seed, 65536*n, source, mode, cap, head, item, step,
                          e2["pins"]()[n], *update, *extra]))


def arms(n, seed):
    """Every arm that needs no other. Long ones sit side by side for the two workers."""
    jobs = {"found-new": arm(n, seed, "residual-age", 2*n),
            "found-old": arm(n, seed, "residual-age", 2*n, old=True),
            "restart": arm(n, seed, "residual-age", 2*n, "heads=restart"),
            "supplied-new": arm(n, seed, "supplied", n//2),
            "supplied-old": arm(n, seed, "supplied", n//2, old=True)}
    # At 16 drawers the two histories are the same setting.
    if n == 64:
        jobs["frozen-new"] = arm(n, seed, "residual", 2*n)
    return jobs


def owners(n):
    return {a: i for i, (_, pulls) in enumerate(layout["layout"](n, 4)) for a in pulls}


def replays(n, seed, growth, pilot):
    """The hosts that found-new admitted, again on the same stream without a creation test.
    If it admitted none there is nothing to replay."""
    if not growth["events"]:
        return {}
    owner, first = owners(n), {}
    events = [(host, at) for at, host, *_ in growth["events"]]
    for host, at in events:
        first.setdefault(owner[host], (host, at))

    def schedule(entries):
        return "schedule=" + ",".join(f"{host}@{at}" for host, at in entries)

    jobs = {"early": arm(n, seed, "scheduled", 2*n, schedule((h, 0) for h, _ in events)),
            "first": arm(n, seed, "scheduled", n//2, schedule(first.values()))}
    if pilot:
        jobs["again"] = arm(n, seed, "scheduled", 2*n, schedule(events))
    return jobs


def same(runs):
    """Heads never reach the creation test, and a schedule stands for the test that made it."""
    found = runs["found-new"]
    if runs["restart"]["growth"]["events"] != found["growth"]["events"]:
        raise ValueError("MISMATCH creation under restart")
    if "again" in runs and any(runs["again"][k] != found[k] for k in ("blocks", "final", "items")):
        raise ValueError("MISMATCH schedule against its creation test")


def run(phase, n, seed, resume):
    runs = climb.batch(phase, n, seed, arms(n, seed), resume)
    runs |= climb.batch(phase, n, seed, replays(n, seed, runs["found-new"]["growth"], phase == "pilot"), resume)
    same(runs)
    return runs


def item_rows(n, seed, name, r):
    owner, parts = owners(n), list(layout["layout"](n, 4))
    errors = {(host, born): d for host, born, _, d in r["final"][7]}
    seen, rows = set(), []
    for v in sorted(r["items"], key=lambda v: v["born"]):
        part = owner[v["host"]]
        chosen, true = v.get("selected"), set(v["true"])
        out = dict(drawers=n, seed=seed, arm=name, host=v["host"], part=part, kind=parts[part][0],
                   copy=int(part in seen), admitted=v["born"], looked=v["looked"],
                   watched=v["watched"], trained=v["trained"], missed=None, extra=None,
                   climbed=None, error=errors[v["host"], v["born"]])
        seen.add(part)
        if chosen is not None:
            out.update(missed=len(true - set(chosen)), extra=len(set(chosen) - true))
            if out["kind"] == "sticking":
                out["climbed"] = int(climb.miss(n, v["line"], True) <= settings["climb_miss"])
        rows.append(out)
    return rows


def state(items, head, old):
    """Why the heads do not know a cause, by the definitions in settings.json."""
    if not items:
        return "missing"
    ready = [v for v in items if old or v["looked"] is not None]
    if not ready:
        return "watching"
    best = min(ready, key=lambda v: v["error"])
    if not old and best["missed"] + best["extra"]:
        return "wrong"
    if not best["error"] < settings["item_cutoff"]:
        return "inaccurate"
    return "read" if head < settings["head_cutoff"] else "unread"


def cause_rows(n, seed, name, r, items):
    last = max(b[0] for b in r["blocks"] if b[0] % 1000 == 0 and (b[0]//1000).bit_count() == 1)
    rows = []
    for part, (kind, _) in enumerate(layout["layout"](n, 4)):
        if kind == "coin":
            continue
        own = [v for v in items if v["part"] == part]
        first = own[0] if own else {}
        rows.append(dict(
            drawers=n, seed=seed, arm=name, part=part, kind=kind, items=len(own),
            admitted=first.get("admitted"), looked=first.get("looked"), trained=first.get("trained"),
            known_at_last_check=int(any(v["looked"] is not None and v["looked"] <= last for v in own)
                                    if not name.endswith("old") else bool(own) and own[0]["admitted"] <= last),
            item=min((v["error"] for v in own), default=None), head=r["final"][6][part],
            state=state(own, r["final"][6][part], name.endswith("old"))))
    return rows


def seed_row(n, seed, name, r, items, causes):
    out = dict(drawers=n, seed=seed, arm=name, failed_at=r["failed"])
    if r["failed"] is not None:
        return out
    growth, parts = r["growth"], list(layout["layout"](n, 4))
    out.update(D=r["final"][1], below=int(r["final"][1] < climb.pins[n]), arrival=r["T"], fine=r["fine"])
    for kind in kinds:
        out[kind] = mean(d for d, (k, _) in zip(r["final"][6], parts) if k == kind)
    for kind in kinds:
        own = [v for v in items if v["kind"] == kind]
        out[kind+"_items"] = len(own)
        if kind != "coin":
            out[kind+"_copies"] = sum(v["copy"] for v in own)
            out[kind+"_item"] = mean(v["error"] for v in own) if own else None
    out.update({k: sum(c["state"] == k for c in causes) for k in states})
    found = [c for c in causes if c["items"]]
    out.update(causes=len(causes), known_at_last_check=sum(c["known_at_last_check"] for c in causes),
               missed=sum(v["missed"] or 0 for v in items), extra=sum(v["extra"] or 0 for v in items),
               unfinished=sum(v["looked"] is None for v in items) if not name.endswith("old") else None,
               last_cause=max((c["admitted"] for c in found), default=None), least_trained=min((c["trained"] for c in found), default=None),
               batches=len({at for at, *_ in growth["events"]}), refused=growth["refused"],
               full_checks=growth["full_checks"], seconds=r["processor_seconds"])
    return out


totals = {"below", "convention_items", "sticking_items", "coin_items", "convention_copies",
          "sticking_copies", *states, "causes", "known_at_last_check", "missed", "extra",
          "unfinished", "refused", "full_checks"}


def summarise(rows):
    """Means over the seeds of one arm. Counts are totals. last_cause is the latest and
    least_trained the smallest."""
    first = rows[0]
    out = dict(drawers=first["drawers"], arm=first["arm"], seeds=len(rows),
               failed=sum(r["failed_at"] is not None for r in rows))
    # A survivor mean could make an unstable update look successful.
    if out["failed"]:
        return out
    out.update(D_min=min(r["D"] for r in rows), D_max=max(r["D"] for r in rows))
    for k in first:
        values = [r[k] for r in rows]
        if k in ("arrival", "fine"):
            out[{"arrival": "arrivals", "fine": "fine_arrivals"}[k]] = sum(v is not None for v in values)
        elif k in totals:
            out[k] = None if None in values else sum(values)
        elif k == "last_cause":
            out[k] = max((v for v in values if v is not None), default=None)
        elif k == "least_trained":
            out[k] = min((v for v in values if v is not None), default=None)
        elif k not in out and k not in ("seed", "failed_at"):
            out[k] = None if None in values else mean(values)
    return out


def verdicts(summary):
    judged = ("supplied-old", "supplied-new", "found-old", "found-new", "restart")
    return {str(n): {s["arm"]: climb.verdict(n, s) for s in summary
                     if s["drawers"] == n and s["arm"] in judged}
            for n in sorted({s["drawers"] for s in summary})}


def tables(prefix, found):
    items, causes, rows, summary = [], [], [], []
    for n in dict.fromkeys(n for n, _ in found):
        names = dict.fromkeys(name for (m, _), r in found.items() if m == n for name in r)
        for name in names:
            group = []
            for seed, r in ((s, r[name]) for (m, s), r in found.items() if m == n and name in r):
                done = r["failed"] is None
                own = item_rows(n, seed, name, r) if done else []
                # An arm that admitted nothing still has every cause, all missing.
                parts = cause_rows(n, seed, name, r, own) if done else []
                group.append(seed_row(n, seed, name, r, own, parts))
                items += own
                causes += parts
            rows += group
            summary.append(summarise(group))
    for name, table in (("items", items), ("causes", causes), ("seeds", rows), ("table", summary)):
        climb.write(f"{prefix}{name}.csv", table)
    return summary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=["pilot", "report"], required=True)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--drawers", type=int, choices=[16, 64], help="run only this size and write no table")
    parser.add_argument("--seeds", type=int, nargs="+", help="run only these seeds and write no table")
    args = parser.parse_args()
    check_seeds(settings["pilot"], report)
    sizes = report if args.phase == "report" else {n: settings["pilot"] for n in report}
    sizes = {n: seeds for n, seeds in sizes.items() if args.drawers in (None, n)}
    known = {s for seeds in sizes.values() for s in seeds}
    if args.seeds and not set(args.seeds) <= known:
        parser.error("seed outside phase")
    inputs = ["lib", "bin/e2.ml", "bin/dune", "dune-project", "runs/e2/study.py", "runs/e2/tables.py",
              "runs/e2/settings.json", "runs/e1-items/table.py", "runs/e2-supplied/study.py",
              "runs/e2-recovery/study.py", "runs/e2-recovery/settings.json", "runs/e2-climb/study.py",
              "runs/e2-climb/settings.json", "runs/e2-climb/selection.json",
              "runs/e2-grouping/selection.json", "reference/expected.txt",
              *(str(root / p) for p in ("study.py", "settings.json", "regenerate.sh"))]
    if git("status", "--porcelain", "--", *inputs):
        parser.error("commit inputs first")
    climb.commit = git("rev-parse", "HEAD")
    climb.compiler = subprocess.check_output(["ocamlc", "-version"], text=True).strip()
    climb.code = digest([git("ls-tree", "-r", "HEAD", "--", *inputs), climb.compiler])
    found = {(n, seed): run(args.phase, n, seed, args.resume)
             for n, seeds in sizes.items()
             for seed in seeds if not args.seeds or seed in args.seeds}
    if args.drawers or args.seeds:
        return
    summary = tables("pilot-" if args.phase == "pilot" else "", found)
    if args.phase == "report":
        save(root / "verdict.json", verdicts(summary))


if __name__ == "__main__":
    main()
