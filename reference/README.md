# Reference numbers

[Experiment protocols](../docs/experiments.md) · [Research plan](../RESEARCH.md)

The protocols quote numbers that an implementation must reproduce. Each
script here computes those numbers from their definitions and compares
them with the value the documents print. A mismatch makes the script
exit with status 1. The scripts need Python 3 and nothing outside its
standard library.

```bash
python3 reference/check_all.py
```

| Script | Covers | How |
|---|---|---|
| `gq_door.py` | E0 items 1 and 2: one GQ(λ) update, the door | arithmetic |
| `flip.py` | E0 item 3, and the flip row of item 7 | exact enumeration |
| `float_reset.py` | E0 item 4, and the float/reset row of item 7 | exact fractions, sums cut below 2^-300 |
| `workshop.py` | E0 item 5, the three drawer rows of item 7, the counts in E2 | closed forms, and a simulation at 16 drawers |
| `drawer_game.py` | E0 item 6 and the oracle values of E3 | exact enumeration |
| `pilot_chain.py` | the pilot figure of 0.0018 in the research plan | one seeded run, not checked |

`check_all.py` runs the first five. `pilot_chain.py` is kept apart: it
reproduces a single exploratory run and asserts nothing.

## What the scripts settle and what they do not

They are a second derivation, independent of the OCaml worlds that
milestone M0 will build. When those worlds exist, both must print the
same values. Until then these scripts are the only executable form of
E0.

Three kinds of figure in the documents are outside their reach.

- **Published results.** The error rates quoted from Holmes and Isbell
  and from the predictive state representation papers are copied from
  those papers.
- **Facts about data.** The description of the speech set in E4 comes
  from its archive page.
- **Statistics that have no closed form here.** In the workshop, the
  local-consistency and exhausted-context statistics come from the
  simulation alone. The scripts check the verdict they lead to and
  print the statistic without a documented value to compare. The
  shares for heads that read the current observation also come from
  the simulation, beside a closed form for a constant answer.

A documented value is written twice, once in the documents and once in
a script. Change both together. A script that fails after an edit to
the documents has found a disagreement between a number and the
sentence that defines it, which is the case these scripts exist for.
