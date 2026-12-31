"""Write the tables of runs/e2-centre from its records and those with today's step. No learner runs.

Read the fixed records that study.py names and write fixed paths in runs/e2-centre only, under the
rules at the head of study.py. A run that is not there has no row. Only found items at 2N may be
there on some of the seeds alone.

lengths.csv says what each run would have shown had it stopped earlier, since a run never looks at
its own length while it learns. Its errors are those of the last check of the doubling grid that
fits. seeds.csv has the final 10,000 pulls. predicted.csv sets the errors beside what the step alone
leaves, and window.csv says how much of an item that has learned its cause a waiting candidate of the
creation test would take up. cells.csv has the final 10,000 pulls of the trained cells and
cells-climb.csv their errors at each check of the doubling grid. cells.json is what their rule says.
"""
import csv
from statistics import mean, median

import study

fresh, layout = study.fresh, study.fresh.found.layout["layout"]
kinds, causes = ("convention", "sticking", "coin"), {n: n//8 + n//4 for n in (*study.small, study.big)}
steps = tuple(study.settings["steps"])


def by_kind(n, b):
    of = [kind for kind, _ in layout(n, 4)]
    return {kind: mean(d for d, k in zip(b[6], of, strict=True) if k == kind) for kind in kinds}


def grown(n, r, end):
    """What was made and removed by a step. Every admission is an event, so items that went count
    too. Only an item that is still there at the end of the run tells of its look, and one that has
    looked never goes."""
    owner = fresh.found.owners(n)
    born = [(at, host) for at, host, *_ in r["growth"]["events"] if at <= end]
    gone = [(owner[host], owner[by]) for at, host, _, by in r.get("removals", []) if at <= end]
    looks, firsts = {}, {}
    for at, host in born:
        firsts.setdefault(owner[host], at)
    for v in r["items"]:
        if v["looked"] is not None and v["looked"] <= end:
            looks[owner[v["host"]]] = min(v["looked"], looks.get(owner[v["host"]], end))
    caused, ready = [p for p in firsts if p < causes[n]], [t for p, t in looks.items() if p < causes[n]]
    arrivals = sorted({at for at, _ in born} - {0})
    return dict(made=len(born), copies_made=sum(owner[host] < causes[n] for _, host in born) - len(caused),
                coin_items=sum(owner[host] >= causes[n] for _, host in born), removed=len(gone),
                wrongly_removed=sum(a != b for a, b in gone), missed=causes[n] - len(caused), not_ready=causes[n] - len(ready),
                all_made_at=None if len(caused) < causes[n] else max(firsts[p] for p in caused),
                all_ready_at=None if len(ready) < causes[n] else max(ready),
                admission_steps=len(arrivals), last_admission=max(arrivals, default=None))


def shown(n, seed, source, step, r, end):
    blocks = [b for b in r["blocks"] if b[0] + study.block <= end]
    coarse = study.doubling(blocks)
    last = coarse[-1]
    return dict(drawers=n, seed=seed, source=source, step=step, pulls=end, T=study.arrives(coarse, study.pin(n)),
                fine=study.arrives(blocks, study.pin(n)), check=last[0], D=last[1], below=int(last[1] < study.pin(n)), **by_kind(n, last),
                **(grown(n, r, end) if source != "oracle" else {}))


def seed_row(n, seed, source, step, r):
    out = dict(drawers=n, seed=seed, source=source, step=step, T=r["T"], fine=r["fine"], D=r["final"][1], second_half=r["selection"],
               **by_kind(n, r["final"]))
    if r["growth"] is not None:
        chosen = [v for v in r["items"] if v["looked"] is not None]
        errors = {(host, at): d for host, at, _, d in r["final"][7]}
        kind = [k for k, _ in layout(n, 4)]
        owner = fresh.found.owners(n)
        times = sorted({at for at, *_ in r["growth"]["events"]})
        out.update(grown(n, r, r["head_updates"]), items=len(r["items"]),
                   gap=median(b - a for a, b in zip(times, times[1:])) if len(times) > 1 else None,
                   pulls_missed=sum(len(set(v["true"]) - set(v["selected"])) for v in chosen),
                   pulls_added=sum(len(set(v["selected"]) - set(v["true"])) for v in chosen),
                   asked=r["growth"]["asked"], refused=r["growth"]["refused"], silenced=sum(r.get("silenced_by_host", [])))
        for k in kinds[:2]:
            out[f"{k}_item"] = mean(errors[v["host"], v["born"]] for v in r["items"] if kind[owner[v["host"]]] == k)
    out.update((k, r[k]) for k in ("head_weights", "head_reserved", "head_auxiliary", "source_weights", "source_reserved", "source_auxiliary",
                                   "test_initial", "test_weights", "head_updates", "source_updates", "test_fits",
                                   "processor_seconds", "steps_per_second", "peak_heap_bytes"))
    return out


def world(n):
    """The mean of a sticking drawer's belief, the variances of the two kinds of belief, and the mean
    squared length of a head's input under either step. See expected() in runs/e2-look/tables.py."""
    def kept(r, p):
        return p*r/(1 - (1 - p)*r)
    closed, bit = kept(1 - 1/n, 1/n), kept((1 - .32/n)**2, 4/n)/4
    refill = kept((1 - 1/n)**2, 1/n) - closed**2
    size = 1 + n/8*bit + n/4*refill
    return 1 - closed, dict(convention=bit, sticking=refill), dict(centred=size, today=size + n/8*.25 + n/4*(1 - closed)**2)


def follow(n, kind, step, labels, bias, late=0):
    """What a head still lacks after each number of labels, by the mean of its update on exact beliefs,
    if it learns nothing for the first `late` labels: the distance of its answer at the mean input and
    the weights on its own cause, on any other convention and on any other sticking drawer. It starts
    without its own cause's weight and with `bias` as the lack of the bias. See expected() in
    runs/e2-look/tables.py. Centred, every weight goes its own way."""
    level, variance, size = world(n)
    own = kind == "convention"
    v, m = (variance[kind], variance["convention"], variance["sticking"]), (.5 if own else level, .5, level)
    count, lack = (1, n//8 - own, n//4 - (not own)), [1., 0., 0.]
    if step == "centred":
        bias += m[0]
    for k in range(max(labels) + 1):
        shift = bias if step == "centred" else bias + sum(c*a*e for c, a, e in zip(count, m, lack))
        if k in labels:
            yield shift, lack, count, v
        if k >= late:
            part = .1/(1 + (k + 1)/1000)/size[step]
            bias -= part*shift
            lack = [e - part*(a*e + (0 if step == "centred" else b*shift)) for e, a, b in zip(lack, v, m)]


def alone(n, kind, step, labels, late):
    """The mean squared error of a head on one kind of cause after each number of labels, had it
    nothing but exact beliefs and its step to go by. It starts at one half, as every head does."""
    return [shift**2 + sum(c*a*e*e for c, a, e in zip(count, v, lack)) for shift, lack, count, v in follow(n, kind, step, labels, -.5, late)]


def predicted(runs):
    """The step alone at 256 beside the runs. Nobody knows when a handed item is good enough to
    learn from, so its rows give two guesses, fixed before the runs."""
    n = study.big
    for source, waits in (("oracle", (0,)), ("supplied", (2000000, 4000000))):
        for step in steps:
            own = [runs[n, seed, source, step] for seed in study.seeds if (n, seed, source, step) in runs]
            if not own:
                continue
            checks = [b[0] for b in study.doubling(own[0]["blocks"])][-5:]
            for wait in waits:
                for kind in kinds[:2]:
                    for i, (at, error) in enumerate(zip(checks, alone(n, kind, step, [at//(2*n) for at in checks], wait//(2*n)), strict=True)):
                        yield dict(source=source, step=step, kind=kind, check=at, wait=wait, step_alone=error,
                                   measured=mean(by_kind(n, study.doubling(r["blocks"])[-5:][i])[kind] for r in own))


def window():
    """Of the weight on one more item, the share that a fit takes up over one evidence window of 512
    labels when its step starts again. The item is taken to answer as the exact belief from the first
    of these labels on. A real one answers one half until its look, and has nothing to take up before.
    At the start the fit is right on average and knows every other cause."""
    for n in (*study.small, study.big):
        level, _, size = world(n)
        for step in steps:
            share = {kind: 1 - next(follow(n, kind, step, [512], -(.5 if kind == "convention" else level)))[1][0] for kind in kinds[:2]}
            yield dict(drawers=n, step=step, squared_length=size[step], **share)


def hours(rows):
    """Core-hours of ten seeds at 256 for each length, from the time per pull of the whole runs."""
    for source in study.sources:
        for step in steps:
            own = [r["processor_seconds"]/r["head_updates"] for r in rows if (r["drawers"], r["source"], r["step"]) == (study.big, source, step)]
            if own:
                yield dict(source=source, step=step, runs=len(own), **{str(per): 10*per*study.big*mean(own)/3600 for per in (65536, 131072, 262144)})


def write(name, rows):
    names = list(dict.fromkeys(k for row in rows for k in row))
    with fresh.e2["output"](study.root / f"{name}.csv") as f:
        out = csv.DictWriter(f, names, lineterminator="\n")
        out.writeheader()
        out.writerows(rows)
    print(name, len(rows), flush=True)


def trained():
    """The two trained cells, once every run of theirs is there."""
    keys = [(n, seed, source, step) for n in study.small for source in study.cells for step in steps for seed in study.seeds]
    runs = {key: study.saved(*key) for key in keys}
    if None in runs.values():
        print("the cells are not all there", flush=True)
        return
    if len({fresh.load(study.path(*key))["program"] for key in keys if study.root in study.path(*key).parents}) != 1:
        raise ValueError("MISMATCH programs of the cells")
    def learned(n, r):
        """The sticking drawers with less than half the error of a constant answer, which is about 0.08."""
        return sum(d < .04 for d, (kind, _) in zip(r["final"][6], layout(n, 4), strict=True) if kind == "sticking")
    write("cells", [dict(seed_row(*key, r), over_target=r["final"][1]/float(study.pin(key[0])), sticking_learned=learned(key[0], r))
                    for key, r in runs.items()])
    write("cells-climb", [dict(zip(("drawers", "seed", "source", "step"), key), check=b[0], D=b[1], **by_kind(key[0], b))
                          for key, r in runs.items() for b in study.doubling(r["blocks"])])
    verdict = study.trained_cells()
    fresh.save(study.root / "cells.json", verdict)
    print(verdict, flush=True)


def main():
    runs = {}
    for n in (*study.small, study.big):
        for source in study.sources:
            for step in steps:
                own = {(n, seed, source, step): study.saved(n, seed, source, step) for seed in study.seeds}
                there = {k: r for k, r in own.items() if r is not None}
                if there and len(there) < len(own) and (n, source) != (study.big, "found-wide"):
                    raise ValueError(f"MISMATCH seeds of {source} with the {step} step at {n}")
                runs.update(there)
    programs = {fresh.load(study.path(*key))["program"] for key in runs if study.root in study.path(*key).parents}
    if len(programs) != 1:
        raise ValueError("MISMATCH programs")
    ends = {n: [65536*n*k for k in ((1, 2, 4) if n == study.big else (1,))] for n in causes}
    write("lengths", [shown(*key, r, end) for key, r in runs.items() for end in ends[key[0]]])
    rows = [seed_row(*key, r) for key, r in runs.items()]
    write("seeds", rows)
    write("predicted", [*predicted(runs)])
    write("window", [*window()])
    write("hours", [*hours(rows)])
    verdict = {}
    for name, rule in (("exact", study.exact_beliefs), ("handed", study.handed_items), ("no_worse", study.no_worse)):
        needs = {"exact": [(study.big, "oracle")], "handed": [(study.big, "supplied")],
                 "no_worse": [(n, s) for n in study.small for s in study.rules["no_worse"]["sources"]]}[name]
        if all((n, seed, s, "centred") in runs for n, s in needs for seed in study.seeds):
            verdict[name] = rule()
    fresh.save(study.root / "verdict.json", verdict)
    print(verdict, flush=True)
    trained()


if __name__ == "__main__":
    main()
