deep-schema
===========

The project DeepSchema explores a cognitive architecture inspired by Gary Drescher's "Made-Up Minds", but based on gradient-based off-policy TD(lambda) learning.

## Research direction · December 2026

Can a learner use an episode to improve a prediction it will later have to
make without the episode? Can it learn what would happen if it acted
differently? We plan to test both questions on one small recurrent learner.

- [Research plan](RESEARCH.md) — hypotheses, architecture, learning rules and milestones
- [Experiment protocols](docs/experiments.md) — streams, controls, estimands and failure cases
- [OCANNL integration](docs/ocannl.md) — existing interfaces, tests to build and potential upstream work

The first deliverable is a controlled one-exposure memory experiment.
These documents describe proposed work. There is no trained model or
implementation in this repository yet.
