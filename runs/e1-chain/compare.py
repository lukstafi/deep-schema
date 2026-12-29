"""Compare a complete local E1 chain rerun with the minix archive in HEAD.

Read only table.py's JSON and CSV records, settings and plain text outputs
in runs/e1-chain. Never parse the printed tables. Across hosts, only check
row counts for the four summaries derived from structured data. Treat the
standalone pilot text as an exact record. Trust the exclusive
checkout and a successful local regenerate.sh with unchanged HEAD, whether
or not it resumed from its cache. This is not a check of provenance for
copied files or unfinished runs. Read only.
Compare shares only up to the first different identity in each event CSV
or each arm's manifest event or candidate list. Continue checking other records.
"""

import csv
import io
from itertools import zip_longest
import json
import math
from pathlib import Path
import platform
import shlex
import subprocess
import sys


ROOT = Path("runs/e1-chain")
ARCHIVE = "df2e80170214b5077e3c8c308be6e03ffdfdd686"
HOST = "minix-amd-linux"
LIMIT = 1e-12
RESOURCES = {"processor_seconds", "steps_per_second", "peak_heap_bytes", "process_peak_rss"}
SCORES = {"host", "mean", "wrong", "loss", "outside", "d_l", "d_r", "d_u", "d_f",
          "item0", "item1", "item2", "item3", "last_item"}
SUMMARIES = {"flip.txt", "float-reset.txt", "long.txt", "pilot-summary.txt"}
MANIFEST_IDENTITIES = {"events": ("at", "path"), "candidates": ("path",)}


def command(text):
    executable, *args = shlex.split(text)
    return Path(executable).parts[-3:], args


class Comparison:
    def __init__(self, same_host):
        self.same_host = same_host
        self.changes = {k: [] for k in ("ordinary scores", "unstable candidates", "failed runs")}
        self.events = 0
        self.errors = []
        self.score_errors = []

    def score(self, where, old, new, *, failed=False, candidate=False):
        if not (math.isfinite(old) and math.isfinite(new)):
            raise ValueError(f"{where}: nonfinite score")
        if old == new:
            return
        # share = 1 - unexplained / total. A nearly exact head can leave
        # almost no error in the denominator. Never exempt a winner.
        group = "ordinary scores"
        if failed:
            group = "failed runs"
        elif candidate and old < -1 and new < -1:
            group = "unstable candidates"
        delta = abs(old - new)
        self.changes[group].append((delta, where, old, new))
        if self.same_host or (group == "ordinary scores" and delta > LIMIT):
            self.score_errors.append(f"{where}: {old} -> {new}")

    def manifest(self, where, old, new, *, field="", failed=False):
        if isinstance(old, dict) and isinstance(new, dict):
            if old.keys() != new.keys():
                self.errors.append(f"{where}: different fields {sorted(old.keys() ^ new.keys())}")
            if field == "arms":
                failed = old["failed"] is not None
                where += f"({old['name']})"
            elif field == "runs":
                where += f"({old['world']} seed {old['seed']})"
            elif field in ("events", "candidates"):
                where += f"({old['path']})"
            for key in old:
                if key not in new or (field == "runs" and key in RESOURCES):
                    continue
                a, b = old[key], new[key]
                label = f"{where}.{key}"
                if field == "runs" and key == "command" and not self.same_host:
                    if isinstance(b, str) and command(a) == command(b):
                        continue
                numeric = (field in ("means", "whole", "half") or
                           (field in ("events", "candidates") and key == "share") or
                           (field == "designated_tests" and key in ("last_share", "previous_last_share")))
                if numeric and type(a) in (int, float) and type(b) in (int, float):
                    self.score(label, a, b, failed=failed, candidate=field == "candidates")
                else:
                    self.manifest(label, a, b, field=key, failed=failed)
        elif isinstance(old, list) and isinstance(new, list):
            if len(old) != len(new):
                self.errors.append(f"{where}: {len(old)} records -> {len(new)}")
            if field == "events":
                self.events += len(old)
            keys = MANIFEST_IDENTITIES.get(field)
            for i, (a, b) in enumerate(zip(old, new)):
                if keys:
                    old_id, new_id = (
                        tuple(row.get(key) for key in keys) if isinstance(row, dict) else ()
                        for row in (a, b)
                    )
                    if old_id != new_id or not old_id or None in old_id:
                        self.errors.append(
                            f"{where}[{i}]: different or missing identity {keys}: {old_id} -> {new_id}")
                        break
                self.manifest(f"{where}[{i}]", a, b, field=field, failed=failed)
        elif type(old) != type(new) or old != new:
            self.errors.append(f"{where}: {old} -> {new}")

    def rows(self, name, before, after, failures):
        left, right = (csv.reader(io.StringIO(s), strict=True) for s in (before, after))
        fields = next(left, None)
        if not fields or fields != next(right, None):
            raise ValueError(f"{name}: missing or changed header")
        kind = name.split("-")[-1]
        scores = {"seeds.csv": SCORES, "events.csv": {"share"},
                  "blocks.csv": set(fields[3:]), "wrong.csv": set(fields[1:]),
                  "pilot.csv": {f"block{i}" for i in range(1, 6)},
                  "verdicts.csv": set()}[kind]
        identity = ("seed", "source", "at", "path")
        event_columns = [fields.index(key) for key in identity] if kind == "events.csv" else []
        aligned = True
        for line, (a, b) in enumerate(zip_longest(left, right), 2):
            where = f"{name}:{line}"
            if a is None or b is None:
                self.errors.append(f"{where}: extra or missing row")
                break
            if len(a) != len(fields) or len(b) != len(fields):
                raise ValueError(f"{where}: wrong column count")
            if not aligned:
                continue
            if event_columns:
                old_event = tuple(a[i] for i in event_columns)
                new_event = tuple(b[i] for i in event_columns)
                if old_event != new_event:
                    self.errors.append(
                        f"{where}: different creation {identity}: {old_event} -> {new_event}")
                    aligned = False
                    continue
            failed = kind in ("seeds.csv", "blocks.csv") and tuple(a[:2]) in failures
            for key, x, y in zip(fields, a, b):
                if x == y or (kind == "pilot.csv" and key in RESOURCES):
                    continue
                if key in scores and x and y:
                    self.score(f"{where} {key}", float(x), float(y), failed=failed)
                    if (name == "long-seeds.csv" and "/4/" in a[1] and key == "item0"
                            and (float(x) < .0012) != (float(y) < .0012)):
                        self.errors.append(f"{where}: crossed the 0.0012 threshold")
                else:
                    self.errors.append(f"{where} {key}: {x} -> {y}")

    def text(self, name, before, after):
        if before == after:
            return
        if (not self.same_host and name in SUMMARIES
                and len(before.splitlines()) == len(after.splitlines())):
            print(f"{name} differs in print. Using the structured scores.")
        else:
            self.errors.append(f"{name}: contents changed")

    def report(self):
        for label, errors in (("Exact mismatches", self.errors),
                              ("Score mismatches", self.score_errors)):
            print(f"{label}: {len(errors)}")
            for error in errors[:8]:
                print("MISMATCH", error)
        for group, changes in self.changes.items():
            detail = ""
            if changes:
                delta, where, old, new = max(changes)
                detail = f", largest |change| {delta:.6g} at {where} ({old} -> {new})"
            print(f"{group}: {len(changes)} differences{detail}")
            if changes and group != "ordinary scores":
                ratio, where, old, new = max(
                    (delta / abs(old) if old else math.inf, where, old, new)
                    for delta, where, old, new in changes)
                print(f"  largest relative change {ratio:.6g} at {where} ({old} -> {new})")
        if self.errors or self.score_errors:
            return 1
        print(f"Matched {self.events} creation events, verdicts and failure steps.")
        return 0


def committed(name):
    return subprocess.check_output(["git", "show", f"HEAD:{ROOT / name}"], text=True)


def compare(host):
    check = Comparison(host.split(".")[0].lower() == HOST)
    print(f"Records: {HOST}. Local rerun: {host}.",
          "Exact scores." if check.same_host else f"Ordinary score limit: {LIMIT:g}.")
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    names = {p.name for p in ROOT.iterdir() if p.suffix in (".json", ".csv", ".txt")}
    expected = set(subprocess.check_output(
        ["git", "ls-tree", "--name-only", "HEAD:runs/e1-chain"], text=True).splitlines())
    expected = {n for n in expected if Path(n).suffix in (".json", ".csv", ".txt")}
    if names != expected:
        raise ValueError(f"missing {sorted(expected - names)}, extra {sorted(names - expected)}")
    # The manifests locate a creation change by world, seed and arm.
    for name in sorted(names, key=lambda n: (not n.endswith(".json"), n)):
        before, after = committed(name), (ROOT / name).read_text()
        if name.endswith(".json") and name != "settings.json":
            a, b = json.loads(before), json.loads(after)
            if a.pop("commit") != ARCHIVE or b.pop("commit") != head:
                raise ValueError(f"{name}: expected minix archive and a full rerun at HEAD")
            if name == "pilot-manifest.json" and not check.same_host:
                print(f"Pilot Python: {a.pop('python')} -> {b.pop('python')}")
            check.manifest(name, a, b)
        elif name.endswith(".csv"):
            mode, _, kind = name.rpartition("-")
            failures = set()
            if kind in ("seeds.csv", "blocks.csv"):
                seeds = csv.DictReader(io.StringIO(committed(f"{mode}-seeds.csv")))
                failures = {(r["seed"], r["source"]) for r in seeds if r["failed"]}
            check.rows(name, before, after, failures)
        else:
            check.text(name, before, after)
    return check.report()


if __name__ == "__main__":
    try:
        sys.exit(compare(platform.node()))
    except (ValueError, KeyError, OSError, csv.Error, subprocess.CalledProcessError) as error:
        sys.exit(f"MISMATCH {error}")
