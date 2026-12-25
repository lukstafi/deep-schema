# Run records

[Experiment protocols](../docs/experiments.md) · [Research plan](../RESEARCH.md)

Each folder holds what one experiment saved, as the protocols ask
under [Record for every result](../docs/experiments.md#record-for-every-result).
A run here is an experiment. None of it is part of `dune runtest` or of
continuous integration.

| Folder | Experiment | Regenerate |
|---|---|---|
| [minimal-float-reset](minimal-float-reset/table.txt) | The [minimal run](../docs/experiments.md#minimal-run-to-schedule-first): tabular one-step heads on float/reset, ten seeds of 100,000 steps | `sh runs/minimal-float-reset/regenerate.sh` |

## What a seed's folder holds

- `manifest.json`: the world, the seed, the settings, the command, the
  commit of the code, the OCaml version, processor time, steps per
  second and peak heap. For each arm it gives the parameters, the
  updates, and D over the whole run and over its last half beside the
  exact figure. It also holds a digest of the stream of actions and
  observations, so a rerun can show that it saw the same stream.
- `blocks.csv`: for each block of steps and each arm, D on each
  question, the share of wrong most-likely predictions, the log loss
  with answers clipped to between 0.001 and 0.999, and the share of
  answers outside the unit interval.
- `summary.txt`: what the run printed, with the exact figures from the
  kernel beside what it reached.

`table.txt` in the experiment's folder summarises the seeds, and
`table.py` rebuilds it from the manifests. The last half of a run is
its steps from the midpoint on, whatever the block size.

A rerun reproduces every figure except the three that measure the
machine: processor time, steps per second and peak heap. The manifest
names no host. The stream depends on OCaml's random number generator,
so a different major version of OCaml may give a different stream; the
digest will show it.
