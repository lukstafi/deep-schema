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
- [Reference numbers](reference/README.md) — scripts that compute every number the protocols quote
- [One exposure and a delay](docs/one-exposure.md) — what the plan of 22 to 24 December established

The first deliverable is a set of small worlds with exact filters and
the numbers they must reproduce. Two of the four worlds exist: flip and
float/reset, in [lib/](lib/), with tests that reproduce their reference
numbers from the world's kernel alone.

```bash
dune runtest
```

The tests need OCaml, dune and zarith. There is no learner yet. The
rest of the documents describe proposed work.
