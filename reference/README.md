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

That runs arithmetic, enumeration, closed forms and the E0, E2 and E4 record
comparisons, plus offline E1 table fixtures. Continuous integration runs
the same command. Request the workshop simulation separately. It uses a
fixed seed and compares the results within a tolerance.

```bash
python3 reference/check_all.py --simulate
```

| Script | Covers | How |
|---|---|---|
| `gq_door.py` | E0 items 1 and 2: one GQ(λ) update, the door | arithmetic |
| `flip.py` | E0 item 3, the flip row of item 7, and E1 settling distances | exact enumeration and conditional means |
| `float_reset.py` | E0 item 4, the float/reset row of item 7, and E1 settling distances | exact fractions, sums cut below 2^-300 |
| `workshop.py` | E0 item 5, the constant and observation shares in item 7, and the counts in E2; with `--simulate`, the drawer verdicts | closed forms; a simulation at 16 drawers when asked |
| `drawer_game.py` | E0 item 6 and the oracle values of E3 | exact enumeration |
| `e0_tables.py` | The tables of E0's learned starts and retention study | rebuild from the saved seed files alone, without Dune or Git, and reject an incomplete set |
| `e1_tables.py` | E1 table pairing, completeness, chain replay and the chain's seed cache | hand fixtures for a truncated arm, different stream digests, a missing checkpoint arm, mixed hosts and replay differences. Two of those delete a creation, which shifts the later events or the remaining candidates. A third stops a cached study and restarts it, then changes its commit, settings and host |
| `e2_steps.py` | E2 item steps in full development and confirmation | compare each saved item command with the selected clock and initial step for its size and reject zero-step and constant-clock examples |
| `e2_reach.py` | When and at what shares the longer histories of E2 admitted sticking drawers, the paired shares of the handles left waiting, and the table of counts and D | print a summary of the saved arm records and compare it with the sentences that quote it, and rebuild the table from `runs/e2-reach/table.csv` |
| `e2_copies.py` | The three tables of E2 on a learner with at most N/2 items | rebuild them from `table.csv`, `removals.csv` and `times.csv` in `runs/e2-copies` |
| `e2_lean.py` | The two result tables of E2 on the smallest learner at 64 drawers, and the shorter table in the research plan and in `runs/README.md`, without the predictions in brackets | rebuild them from `table.csv` and `pairs.csv` in `runs/e2-lean` |
| `e2_costs.py` | The processor time, throughput, peak memory, weights and updates that E2 asks of each run | require them in every run record of E2, and in the run that each receipt of a replay names, and refuse records that lost one |
| `e4.py` | The E4 score tables, stays and changes, item counts, and selected mistake counts in the prose. For the variation diagnostic, the test mistakes with live inputs, test means and training means, the mistakes saved in total and by each of the two steps, and the claim that variation within actions accounts for most of the improvement | comparison with the saved manifest and blocks, including growth arms against `current-copy`. The claim holds when removing the variation saves more than half of the total |
| `pilot_chain.py` | the pilot figure of 0.0018 in the research plan | one seeded run, not checked |

`check_all.py` runs all but the last script. `pilot_chain.py` reproduces
a single exploratory run and has no assertions.

## The same numbers from the OCaml worlds

Milestone M0 builds each world in OCaml with its exact filter
or solver. The tests in [test/](../test/test_worlds.ml) compute the
numbers again from that code and compare them with the same
documented values:

```bash
dune runtest
```

That covers E0 items 1 and 3 through 7. The [item tests](../test/test_items.ml)
check the two benchmark rows of item 7. The
[workshop tests](../test/test_workshop.ml) check the three drawer rows
and the counts in E2. To square the filter's answer, they ask how often
two independent draws from the same belief would both open the drawer.
The two draws together have at most four states per cause.
The two derivations share no code. The
scripts here use what is known about each world, such as the count of
floats since the last reset. For flip and float/reset the OCaml tests
use only the world's kernel. They solve for the stationary distribution
and enumerate what an observer can have seen.

The [drawer tests](../test/test_drawer.ml) work back from each possible
pull to the choice before the mark. They also check the E3 oracle
values and the limits of the forecasts.

The tests of the bank in [test/test_bank.ml](../test/test_bank.ml)
compare two more routes to the same values. The weights a one-step
head settles at give D and the share of wrong calls in floating point,
and those must agree with the exact fractions. The scripts and bank
tests also check E1's mean one-step D over first actions.

The bank tests also check the settling distances of the two-step heads
quoted in E1. The scripts compute them from the conditional mean of the
final outcome and the one-step answer at the middle step. Flip gives
fractions directly. Float/reset uses the probabilities indexed by the
number of floats since the last reset and pins nine decimal places.

[expected.txt](expected.txt) holds the documented values, and both
sides read it. A fraction or an integer there must be
matched within 1e-12, and a decimal to half a unit in its last printed
place plus 1e-12. The scripts for what has no OCaml counterpart yet
still carry their documented values in their own text.

When both derivations agree beyond a documented decimal, add a
`.pinned` entry beside it and check both entries. Use a fraction when
an exact form is easy to derive. Otherwise pin at least nine decimal
places when both computations support them. A pinned decimal uses
half a unit in its last printed place. For a numerical fit,
pin only as many places as both computations reliably reproduce.
For example, rounding in the float/reset line searches affects their
fitted coefficients more than it affects the resulting D. Reuse a
fraction check that already covers the same quantity, as for
`float_reset.occupied.decimal`.

## What the scripts settle and what they do not

They are a second derivation, independent of the OCaml worlds. Where a
world exists in both, both must reproduce the same documented values.
For the door they are still the only executable form of E0.

Three kinds of figure in the documents are outside the scripts' exact checks.

- **Published results.** The error rates quoted from Holmes and Isbell
  and from the predictive state representation papers are copied from
  those papers. Makino and Takagi's errors are read from their plots.
- **Facts about data.** The description of the speech set in E4 comes
  from its archive page.
- **Workshop statistics estimated by the simulation.** Python checks
  local consistency and exhausted context by simulation. OCaml computes
  these values exactly.

For sticking drawers Python obtains the share explained by history
for heads that read the current observation from the joint stationary
probabilities of two drawers. It agrees with OCaml at 0.312054148191.
The constant-answer share is 225/721. Both round to 0.31.
For convention and coin drawers the last outcome leaves the answer at
one half, so their observation and constant shares agree exactly.

A documented value appears in the documents and has a counterpart in
`expected.txt`, a script, or the saved E4 manifest and blocks.
A check that fails after an edit to the documents has found a
disagreement between a number and the sentence that defines it.
