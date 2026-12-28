"""Summarise complete unedited report JSON after study.py succeeds.
Write only seeds.csv and table.csv in its fixed folder with the same
directory and single-link regular file restrictions as study.py.
"""
import csv
import json
from statistics import mean

from study import block, comparisons, e2, kinds, report, root, validate


def rows(n, arm, m, step):
    for seed in report:
        path = root / "report" / f"{n}-{seed}" / f"{arm}-{step}.json"
        record = json.loads(path.read_text())
        r = record["result"]
        if r["failed"] is not None or e2["checksum"](r) != record["checksum"]:
            raise ValueError(f"MISMATCH incomplete record {path}")
        b = block(r, n, m)
        validate(n, arm, b)
        out = dict(N=n, arm=arm, multiple=m, step=step, seed=seed,
                   head_weights=r["head_weights"], source_weights=r["source_weights"],
                   fixed_weights=r["fixed_weights"], D=b["D"], coin=b["coin"])
        for kind in kinds:
            k = b[kind]
            out[kind] = k["head"]
            out[kind+"_item"] = k["item"]
            count = k["idle"]["pairs"] + k["touch"]["pairs"]
            for name in ("offered", "used"):
                out[kind+"_"+name+"_per_pair"] = (k["idle"][name]+k["touch"][name])/count
            for name in ("touch", "idle"):
                c = k[name]
                out[kind+"_"+name+"_per_map"] = c["used"]/c["learned"] if c["learned"] else None
                out[kind+"_"+name+"_variance"] = c["variance"]
        for label, (count, error) in zip(("first", "quarter", "one", "later"), b["gaps"][1:], strict=True):
            out[label+"_count"] = count
            out[label+"_item"] = error
        yield out


def write(name, data):
    with e2["output"](root / name) as f:
        writer = csv.DictWriter(f, data[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(data)


def main():
    seeds, table = [], []
    for n in e2["sizes"]:
        choices = json.loads((root / f"selection-{n}.json").read_text())["choices"]
        selected = {(c["arm"], c["multiple"]): c for c in choices}
        for spec in dict.fromkeys(comparisons(n, selected)):
            group = list(rows(n, *spec))
            seeds.extend(group)
            summary = {}
            for k in group[0]:
                xs = [row[k] for row in group]
                if k in ("N", "arm", "multiple", "step"):
                    summary[k] = xs[0]
                elif k != "seed":
                    summary[k] = None if None in xs else mean(xs)
            for k in ("D", *kinds):
                summary[k+"_min"] = min(row[k] for row in group)
                summary[k+"_max"] = max(row[k] for row in group)
            table.append(summary)
    write("seeds.csv", seeds)
    write("table.csv", table)


if __name__ == "__main__":
    main()
