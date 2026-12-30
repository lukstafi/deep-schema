"""Count how often a look loses a pull that matters, for looks of 1,024 and 512 labels on the
trial's streams. test/looks/looks.ml has the count and says which looks it takes. Writes
looks.csv and trains nothing. Run after a build, from the top of the repository.

It writes that one fixed path, by the writer of tables.py and on the terms that study.py states
for this folder: an exclusive checkout, and no links, FIFOs or devices in place of the file."""
import json
import subprocess

import study
import tables

counter = "_build/default/test/looks/looks.exe"
columns = ("looks", "with_a_loss", "weakest_evidence", "bar", "changed_handles", "noticed", "by_first_look", "by_second_look", "last_noticed_at")


def places(n, seed):
    return json.loads(subprocess.check_output([str(study.exe), "--places", str(n), "4", str(seed)]))


def count(n, own, before, labels, data):
    line = subprocess.check_output([counter, *map(str, (n, before + 1, labels, *own))], input=data)
    return dict(zip(columns, line.decode().strip().split(",")))


def main():
    rows = []
    for n in study.sizes:
        for seed in study.seeds("trial"):
            command = study.generator(n, seed)
            data = subprocess.check_output(command)
            rows += [dict(drawers=n, seed=seed, labels=labels, **count(n, places(n, seed), int(command[5]), labels, data)) for labels in (1024, 512)]
    tables.write("looks.csv", rows)


if __name__ == "__main__":
    main()
