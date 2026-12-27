deep-schema
===========

The project DeepSchema explores a cognitive architecture inspired by Gary Drescher's "Made-Up Minds", but based on gradient-based off-policy TD(lambda) learning.

## Research direction · December 2026

A learner can prepare for goals it has not met by predicting what many
ways of behaving would achieve. Who poses the questions? Drescher's
schema mechanism invents them, including state for conditions it cannot
see. We plan to test those rules as a way to grow a bank of off-policy
predictions, on worlds small enough that every answer can be computed.

- [Research plan](RESEARCH.md) — what can and cannot be derived, the learner and the milestones
- [Experiment protocols](docs/experiments.md) — worlds, reference numbers, comparisons and decision rules
- [OCANNL integration](docs/ocannl.md) — existing interfaces, tests to build and potential upstream work
- [Reference numbers](reference/README.md) — exact derivations, comparisons with saved records, and documented exceptions
- [Run records](runs/README.md) — what each run saved and how to regenerate it
- [One exposure and a delay](docs/one-exposure.md) — what the plan of 22 to 24 December established

The first deliverable is a set of small worlds with exact answers and
the numbers they must reproduce. Flip, float/reset and the
[workshop](lib/workshop.ml) have exact filters. In the workshop,
pulling one handle can reveal which handle opens each of four
drawers. The [drawer game](lib/drawer.ml) has a solver
that checks which goals the forecasts cover and when the best policy
changes. The tests reproduce the reference numbers for all four.

```bash
dune runtest
```

The tests need OCaml, dune and zarith. The first run with a learner is
the [minimal run](docs/experiments.md#minimal-run-to-schedule-first):
tabular one-step heads on float/reset, which reach the exact figures.
Its records are in [runs/](runs/README.md).

```bash
dune exec bin/minimal_run.exe
```

The second is [E1 with the questions given](docs/experiments.md#e1--two-benchmarks-with-published-answers):
a bank of GQ(λ) heads on both benchmarks, answering one-step and
two-step questions. Each head lands where the kernel says it should.

```bash
dune exec bin/e1_given.exe -- --world flip
```

The [trace cell and GRU](lib/cell.ml) can supply recurrent state. Their
[tests](test/test_cell.ml) check gradients. Both ran on [speech frames](docs/experiments.md#e4--speech-frames).
[Repeating each sensor’s current value](runs/e4/table.txt) made the
fewest mistakes on both training and test. The
[item test](docs/experiments.md#can-items-stay-switched-on) made
no items at the reference threshold. A stress run kept 100.

The [one-item comparison](docs/experiments.md#e1-with-one-item)
uses the trace cell and three other ways to maintain state. The
[tests](test/test_items.ml) reproduce the creation decisions from the
kernel. The [runs](runs/README.md) show what each source gives the bank.

The [chain comparison](docs/experiments.md#e1-with-chains) asks
whether four supplied predictions learn the float/reset filter,
how often the online tests discover them and how long each source
takes to reach the accuracy threshold.
