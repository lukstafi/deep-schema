"""Read only completed E2 records passed by study.py. Its fixed-path
writer and recovery boundary apply to every CSV here. No user paths.
"""
import csv
from collections import defaultdict
from math import log
from statistics import mean, median, quantiles


def spread(values):
    if not values:
        return [None] * 3
    if len(values) == 1:
        return values * 3
    return quantiles(values, n=4, method="inclusive")


def times(group, grid):
    return {seed: r[grid] for seed, r in group.items() if r[grid] is not None}


def ratio(a, b):
    paired = [a[k]/b[k] for k in a.keys() & b.keys()]
    return [median(a.values()) / median(b.values()) if a and b else None,
            len(paired), *spread(paired)]


def layout(n, group):
    for i in range(n//(2*group)):
        yield "convention", range(i*2*group, (i+1)*2*group)
    for a in range(n, 2*n, 2):
        yield ("sticking" if a < 3*n//2 else "coin"), range(a, a+2)


def coverage(n, group, growth):
    parts = list(layout(n, group))
    owner = {a: i for i, (_, hosts) in enumerate(parts) for a in hosts}
    live = [set() for _ in parts]
    first = [None] * len(parts)
    causes = n//(2*group) + n//4
    all_at = None
    events = growth["events"]
    evicted = coins = sticks = 0
    for j, (at, host, _, _, old) in enumerate(events):
        if old is not None:
            evicted += 1
            live[owner[old]].remove(old)
        i = owner[host]
        live[i].add(host)
        if first[i] is None:
            first[i] = at
        coins += parts[i][0] == "coin"
        sticks += parts[i][0] == "sticking"
        if all_at is None and (j+1 == len(events) or events[j+1][0] != at) and all(live[:causes]):
            all_at = at
    counts = [growth[k] for k in ("alive", "asked", "refused", "deferred")]
    distinct = [sum(v > 0 for v in growth[k]) for k in ("requests_by_host", "refusals_by_host")]
    metrics = [*counts, *distinct, len(events), evicted, coins, sticks,
               sum(map(bool, live[:causes])), sum(max(0, len(s)-1) for s in live[:causes]),
               growth["full_checks"], growth["refusing_checks"]]
    return metrics, all_at, first, live


def surviving_scores(events, scores):
    latest = {host: at for at, host, *_ in events}
    return {host: d for host, at, _, d in scores if latest[host] == at}


def summarize(folder, output, rows):
    groups = defaultdict(dict)
    fields = "N group question source mode".split()
    counts = ("alive asked refused deferred asking_hosts refused_hosts admitted evicted "
              "coins sticks covered duplicates full_checks refusing_checks").split()
    metrics = defaultdict(list)
    with output(folder / "causes.csv") as f, output(folder / "resources.csv") as resources:
        causes = csv.writer(f, lineterminator="\n")
        costs = csv.writer(resources, lineterminator="\n")
        causes.writerow(fields + "seed part kind first all_at end_hosts final_D item_D".split())
        keys = ("host_id head_weights head_reserved source_weights source_reserved head_auxiliary source_auxiliary test_initial test_weights "
                "head_updates source_updates test_fits processor_seconds steps_per_second peak_heap_bytes").split()
        costs.writerow(fields + ["seed", *keys])
        for (n, group, seed, q, src, mode, *_), r in rows:
            arm = n, group, q, src, mode
            groups[arm][seed] = r
            costs.writerow([*arm, seed, *(r[key] for key in keys)])
            g = r["growth"]
            if not g:
                continue
            values, all_at, first, live = coverage(n, group, g)
            if src != "supplied" and g["asked"] != len(g["events"]) + g["deferred"] + g["refused"]:
                raise ValueError("MISMATCH proposal accounting")
            if r["failed"] is None:
                metrics[arm].append(values)
            final = r["final"]
            scores = surviving_scores(g["events"], final[7]) if final else {}
            for i, (kind, _) in enumerate(layout(n, group)):
                items = [f"{host}={scores[host]}" for host in sorted(live[i]) if host in scores]
                causes.writerow([*arm, seed, i, kind, first[i], all_at,
                                 " ".join(map(str, sorted(live[i]))),
                                 final[6][i] if final else None, " ".join(items)])
    with output(folder / "table.csv") as f, output(folder / "ratios.csv") as pairs:
        table, ratios = csv.writer(f, lineterminator="\n"), csv.writer(pairs, lineterminator="\n")
        table.writerow(fields + ("grid causes attempts arrivals failures majority q1_T median_T q3_T "
                                "q1_logT median_logT q3_logT final_D full_seeds refusing_seeds").split() + counts)
        ratios.writerow(fields + "grid comparison cell_arrivals item_arrivals ratio joint q1_pair median_pair q3_pair".split())
        for arm, runs in sorted(groups.items()):
            n, group, q, src, mode = arm
            complete = [r for r in runs.values() if r["failed"] is None]
            binding = [sum(r["growth"][k] is not None and (k == "first_full" or r["growth"][k] > 0)
                           for r in complete if r["growth"]) for k in ("first_full", "refusing_checks")]
            for grid in ("T", "fine"):
                a = times(runs, grid)
                table.writerow([*arm, grid, n//(2*group)+n//4, len(runs), len(a), len(runs)-len(complete),
                                2*len(a) > len(runs), *spread(list(a.values())),
                                *spread([log(v) for v in a.values()]),
                                mean(r["final"][1] for r in complete) if complete else None,
                                *binding, *([mean(col) for col in zip(*metrics[arm])] if metrics[arm]
                                            else [None]*len(counts))])
                if src in ("trace", "gru"):
                    for target, variant in (("supplied", "fixed"), ("residual", "parallel"),
                                            ("residual", "serial")):
                        b = times(groups[n, group, q, target, variant], grid)
                        ratios.writerow([*arm, grid, target+"-"+variant, len(a), len(b), *ratio(a, b)])
