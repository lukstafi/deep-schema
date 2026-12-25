# Run records

[Experiment protocols](../docs/experiments.md) · [Research plan](../RESEARCH.md)

Each folder holds what one experiment saved, as the protocols ask
under [Record for every result](../docs/experiments.md#record-for-every-result).
A run here is an experiment. None of it is part of `dune runtest` or of
continuous integration.

| Folder | Experiment | Regenerate |
|---|---|---|
| [minimal-float-reset](minimal-float-reset/table-100-seeds.txt) | The [minimal run](../docs/experiments.md#minimal-run-to-schedule-first): tabular one-step heads on float/reset, 100,000 steps a seed | `sh runs/minimal-float-reset/regenerate.sh` |

## What a seed's folder holds

- `manifest.json`: the world, the seed, the settings, the command, the
  commit of the code, the OCaml version, processor time, steps per
  second and peak heap. For each arm it gives the parameters, the
  updates, and D over the whole run and over its last half beside the
  exact figure. It also holds a digest of the stream, one line
  "action observation" for each step taken, so a rerun can show that it
  saw the same stream.
- `blocks.csv`: for each block of steps and each arm, D on each
  question, the share of wrong most-likely predictions, the log loss
  with answers clipped to between 0.001 and 0.999, and the share of
  answers outside the unit interval.
- `summary.txt`: what the run printed, with the exact figures from the
  kernel beside what it reached.

`table.txt` in the experiment's folder summarises the seeds kept there,
and `table.py` rebuilds it from the manifests. The last half of a run
is its steps from the midpoint on, whatever the block size.

The minimal run keeps seeds 1 to 10 in full. `table-100-seeds.txt` is
the same table over seeds 1 to 100. The records of seeds 11 to 100 are
not kept: `regenerate.sh` runs them again to rebuild that table.

The code that writes these records is shared by every experiment:
[lib/run.ml](../lib/run.ml) for the loop, [lib/tally.ml](../lib/tally.ml)
for the windows and [lib/record.ml](../lib/record.ml) for the files.

A rerun reproduces every figure except the three that measure the
machine: processor time, steps per second and peak heap. The manifest
names no host. The stream depends on OCaml's random number generator,
so a different major version of OCaml may give a different stream; the
digest will show it.
