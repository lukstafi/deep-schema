# Experiments and decision rules

[Research plan](../RESEARCH.md) · [OCANNL contracts](ocannl.md)

Treat these as starting protocols. Use development seeds to settle step
sizes, thresholds and stream lengths. Publish a versioned manifest
before inspecting the confirmation seeds. Keep generated streams,
including those on which a method fails. A change made after seeing a
confirmation result starts a new exploratory series.

Each small world has an exact filter or solver. It gives the true
answer to every question at every step, whichever action was taken.
The primary measure is **D**, the squared distance between a head's
answer and the exact one, averaged over steps and over the questions
named. D needs no importance weights and no clipping. It is computed on
the raw output of a head, which is linear and can leave the unit
interval. Report the share of outputs that do. For log loss clip the
output to between 0.001 and 0.999. Report log loss and the share of
wrong most-likely predictions beside D, since the published tables use
the latter.

## E0 · Numbers to reproduce first

The tests for M0 and M1 concern the numbers derived here. Published
results are for comparison only. A mismatch on a test points to a bug
in the world, the filter or this page. The scripts in
[reference/](../reference/README.md) compute the test values from
their definitions and compare them with the numbers printed here.
The OCaml tests check items 1 and 3 through 7 under `dune runtest`.

1. **One update.** For a scalar terminal step let x=1, θ=0.2, w=0.1,
   old trace zero, c=1, α=0.1 and α_w=0.2. Then δ=0.8, the new θ is
   0.28 and the new w is 0.24. For a nonterminal trace with x=1,
   previous trace 2, γ=1, λ=0.5 and ρ=2, e must be 3. Setting ρ to
   zero returns e to 1.
2. **The door.** At a junction a detour ends the episode with reward 2
   and approaching a door gives 0. At the door, opening gives 6 and
   giving up gives 0. The discount is 0.9. The behaviour approaches
   half the time and then opens a quarter of the time. "Approach, then
   open" is worth 5.4. Reweighting whole episodes gives one episode in
   eight a weighted return of 43.2 and the rest zero, with mean 5.4 and
   standard deviation 14.29. Bootstrapping from the value of opening
   gives 0.9 × 6 with no ratio. A behaviour that always takes the
   detour supports neither estimate, and the learner must say so. In
   general a routine whose every step the behaviour follows with
   probability p gives a whole-episode weight with relative standard
   deviation √(p^−k − 1) after k steps, 2.65 at p=½ and k=3.
3. **flip.** Two hidden states, left and right. Action l moves left, r
   moves right, u stays. The observation is 1 when the state changed
   and 0 otherwise. Choose among the three actions uniformly. With no
   history the share of wrong predictions is 1/3. Reading the k
   previous actions leaves (1/3)^(k+1). Knowing the state leaves zero.
   For the question "move left, see 1" D is 1/4 with no history and
   1/4 × (1/3)^k with k previous actions. Holmes and Isbell report
   0.331 without invented items and 0.020 with them.
4. **float/reset.** Five states in a row, the reset state at the right
   end. Action f moves one state left or right with equal chance and
   stays put when it would leave the row. Action r jumps to the reset
   state. The observation is 1 when r is taken in the reset state and
   0 otherwise. Choose between the two actions uniformly. The answer
   to "reset, see 1" after k floats since the last reset is p[k], with
   p = 1, 1/2, 1/2, 3/8, 3/8, 5/16, 5/16 and
   p[k+4] = (1 − p[k])/16 + (3/4) p[k+2]. The reset state is occupied
   153/209 = 0.732 of the time. The share of wrong predictions is
   28/209 = 0.1340 with no history and 97/836 = 0.1160 for the exact
   filter. The previous action alone also reaches 0.1160, because
   p[1] and p[2] sit exactly at one half. Published: 0.134 and 0.136
   for the schema learner, 0.115 for the predictive state
   representation. D on the reset question is 0.0739 for a constant
   answer. An observation of 1 means the last action was a reset from
   the reset state, so the next reset succeeds. A head that reads the
   current observation answers 1 after a 1 and 0.577 after a 0, and
   its D is 0.0324. It still predicts 1 everywhere, so its share of
   wrong predictions stays at 0.1340. Reading the previous action
   gives D of 0.0021. One item set to 1 after a reset and updated as
   0.334 + 0.178 y after a float reaches 0.0012. Learning the value
   after a reset as well lowers that by less than 0.000001. With an
   offset and a linear update on each float, four chained predictions
   are exact and three are not. The [test](../reference/float_reset.py)
   asks whether the next p is an offset plus a linear combination of
   the preceding three or four.

   **Is the published Float-Reset the same world?** Yes, in the
   description that [Makino and Takagi, §4](https://www.snowelm.com/~t/research/pub/Makino2008ICML.pdf#page=5)
   cite for the tasks without rewards.
   [McCracken (2005), pp. 6–7 and Appendix B.1, pp. 84–85](https://doi.org/10.7939/r3-fnva-ry67)
   gives the same five states. A float chooses left or right equally
   and stays put if it would cross an end (Fig. B.1). It always
   gives 0. Reset returns to the right end and gives 1 exactly when
   it started there.
   Makino and Takagi refer generally to Cassandra's repository.
   McCracken names Float-Reset as the one task he took from elsewhere
   (p. 84). His four nonempty tests ask for 0 on reset after zero to
   three floats (§B.1). Their probabilities are the complements of
   our four chained predictions.

   McCracken scores the next observation given the history and the
   chosen action (§§4.2.1 and 4.2.4, pp. 36–37 and 44). After a reset,
   the position is known. Each float then gives no information about
   which way it moved. So after k floats the oracle's probabilities
   of 1 are exactly 0 for float and p[k] for reset, as in
   [our filter](../lib/float_reset.ml). His online score averages squared
   errors over both observations. For complementary predictions
   this gives the same error as scoring just the probability of 1.

   [Makino and Takagi](https://www.snowelm.com/~t/research/pub/Makino2008ICML.pdf#page=6)
   (§4, Fig. 3c) score the selected action against an observation
   probability computed from the world. They plot mean squared error
   in blocks of 10,000 steps under uniform random actions. With the
   oracle above this estimates D averaged over both actions. They
   give no separate transition table or oracle update to check
   their implementation against. At 1.4 million steps the
   plot reads about 10⁻⁶ with or without online expansion. The
   network stays at two nodes. A larger network expanded before
   training reaches the plot's lower edge (10⁻⁷) around 600,000 steps.

   **How can two nodes suffice?** Their starting network has one
   prediction per action (§3). Two exact answers lose information.
   After one or two floats they are identical (0 for float, 1/2 for
   reset), yet one more float leaves the reset answer at 1/2 in the
   first case and 3/8 in the second. But their update feeds both
   predictions through a sigmoid, separately for each action (§2,
   eqs. 1–3). A small error can carry information.

   Here is one example with fixed weights. R and F give the predicted
   probabilities of 1 on reset and float. Write σ(x) = 1/(1 + exp(−x)).
   Either reset observation sets (R, F) to (σ(10), σ(−8.885)).
   The two observation weights can be equal in eq. 3, since the bit
   and its complement sum to 1. A float updates both predictions
   from the old pair.

   - R′ = σ(0.221 − 0.082 R − 1000 F)
   - F′ = σ(−5.94 − 2.69 R + 26.56 F)

   After one and two floats F is about 0.00018 and 0.00069.
   The weight −1000 makes that difference count on the next float.
   The [calculation](../reference/float_reset.py) bounds the mean
   squared error under uniform independent actions below 10⁻⁶.
   In the long run the chance of k floats since reset is 2^−(k+1).
   Each next action gets half that weight. The omitted tail costs at
   most its mass since each squared error is at most one.

   **Does the pair learn this solution?** Neither start reached the
   plotted error in [30 fresh runs](../runs/e0-td-net/table.txt).
   At the last labelled tick of Fig. 3c (14 × 100,000 steps), the
   no-expansion curve lies near the 10⁻⁶ line on the log scale.
   We read it by eye to the nearest power of ten. We compared the
   median error in the 10,000 steps ending there with that order
   of magnitude or better (at most √10 × 10⁻⁶).

   | Start | Median | Range | Seeds below 10⁻⁶ |
   |---|---:|---:|---:|
   | Small random weights | 0.000634 | 0.000591–0.000690 | 0/30 |
   | Zero weights | 0.000634 | 0.000591–0.000690 | 0/30 |
   | Fixed example above | 0.000000133 | 0.000000124–0.000000149 | 30/30 |

   The selected learner started at a median of 0.0130 in the first
   block and ended at 0.000633 at 1.5 million steps. At the comparison
   point its mean error on reset was 0.00125. That is close to the
   0.0012 of one linear item and below the 0.0021 of reading only
   the previous action. On float alone its error was 0.0000245.
   All three rows saw the same streams. Only the first two learned.

   **What survived in the pair?** After one and two floats the
   selected learner gave different answers where both reset answers
   should be ½. Its mean R fell from 0.505 to 0.431, then to 0.419
   after a third float. By the sixth float R had barely moved, to
   0.417, while the exact answer fell from 0.375 to 0.3125. F rose
   from 0.00170 to 0.00519 between the first two floats. The pair
   distinguished these histories but made too little use of the
   difference in F.

   To see why, freeze each network at the comparison point. From
   the same pair try either reset observation, then successive floats.
   Compare the input to the reset sigmoid on the third float with
   that on the second. Each prediction contributes its change times
   its weight. For either reset observation the mean contributions
   were about −0.002 from F and −0.046 from R. The learned weight
   from F averaged −0.57. In the fixed example F alone contributed
   about −0.509, close to the change needed to go from ½ to ⅜.
   So the small network can store the distinction cheaply in F.
   This learning rule did not find that use of it in these runs.

   **Rule and choices.** Our [implementation](../td_net/td_net.ml)
   uses the two observation questions without expansion (§3).
   Save the inputs x and the prediction y for the action taken.
   After observing bit o, compute the next pair with the old weights.
   Then add α(o − y)y(1 − y)x to the row that gave y (§2, eq. 9).
   We take the condition in eq. 6 to refer to the action that
   produced o, following the order on p. 3 and
   [Tanner and Sutton, Fig. 3](https://icml.cc/Conferences/2005/proceedings/papers/112_TDLambdaNetworks_TannerSutton.pdf).
   Both questions end here, so the trace has just one term of
   weight 1 even with λ = 0.9. We start α at 0.1 and halve it
   after 800,000 steps and each further 100,000 (§4, p. 5 and the
   vertical lines in Fig. 3c). We run to the right edge of the plot.

   These are our results under [recorded choices](../runs/e0-td-net/settings.json).
   Sections 2–4 give no starting weights or predictions, initial
   history, seeds, trial count or averaging rule for Fig. 3c.
   We use the filter above, start in its stationary distribution
   and take one unscored step with both incoming predictions at ½.
   On three development seeds, independent uniform weights from
   −0.1 to 0.1 gave mean error 0.00062085 at the comparison point,
   against 0.00062125 for zeros. We chose the random start before
   the 30 runs and kept zeros for comparison. Fig. 3c gives no
   fitted weights. The difference from the plot remains unexplained.

   **Does the update keep the hand-set solution?** Give every arm the
   hand-set weights and keep the same warm-up. Use 1.5 million steps
   on each stream. Score only the predictions made after the first
   reset. Compare the published schedule from its beginning with the
   frozen pair. The [pilot](../runs/e0-td-net/69001.json) crossed the
   10⁻⁶ block limit and still had error above it in block two, at
   0.000448. This triggered a third arm on the [30 fresh
   streams](../runs/e0-td-net/retention.txt) with a constant step of
   0.00078125, the published rate at 1.4 million steps. Every arm sees
   the same stream for a given seed.

   | Step schedule | Median error at 10,000 | At 800,000 | At 1,400,000 | At 1,500,000 |
   |---|---:|---:|---:|---:|
   | Published | 0.000310 | 0.000320 | 0.00000456 | 0.00000163 |
   | Constant late step | 0.000000557 | 0.00000247 | 0.00000194 | 0.00000130 |
   | Frozen | 0.000000134 | 0.000000134 | 0.000000136 | 0.000000136 |

   The error before the first reset is kept apart. The hand-set pair
   counts from a reset, and the neutral start of ½ and ½ stands for no
   such count. On 17 of the 30 streams the unscored step was a float.
   There one to six predictions came before the first reset had been
   seen, 31 in all. Their mean error on a stream ran from 0.215 to 0.846
   and agreed across the three arms to the six digits in the table.
   The first reset clears the neutral start, so this error says
   nothing about learning.

   From the first reset on, the frozen arm stayed below 10⁻⁶ in every
   block on all 30 streams. Both trained arms crossed that limit on
   every stream. The published step lost the solution within the first
   10,000 steps. With the late step the loss built up. Its median was
   lowest in the first block and highest, at 0.00000318, in the block
   ending at 810,000 steps. At 800,000 steps the published arm's
   median error was about 2,400 times the frozen arm's. The late step
   was 128 times smaller in that block and cut the median excess over
   frozen about 137-fold. This points to the step size as a cause of
   the early loss. The published arm largely recovered as its step
   shrank. The late arm's median fell over the last three checkpoints
   but ended above its first block, so that fall is not a full
   recovery. On the final block the median paired errors were still
   about 12 times the frozen error for the published schedule and 10
   times for the constant late step.

   The strongest weight movement was much smaller by the end. For the
   published schedule, the median across seeds of the largest change
   among the 16 weights was 0.122 at 800,000 steps and 0.0159 at the
   end. In a frozen probe after reset bit 0 and six floats, R at
   800,000 steps ranged from 0.235 to 0.452 across seeds. It ended
   between 0.307 and 0.325, around the exact 0.3125. At the end the
   median contribution of F to the change in the reset logit
   was −0.507 for the published schedule and −0.510 for the
   constant late step, close to the fixed pair's −0.509.
   At the 1.4 million step tick, the published schedule still
   misses the Fig. 3c comparison above (at most √10 × 10⁻⁶).
   The constant late step meets it. With the same published schedule,
   giving the learner the hand-set weights cuts median error from
   0.000634 to 0.00000456 at that tick. Most of the earlier gap
   therefore came from finding the solution. Both steps still
   leave some loss by the end of this run.
5. **The workshop.** With the [default settings](#e2--the-workshop) at
   16 drawers, the three kinds of drawer have reliability 0.50, 0.52
   and 0.50. The exact filter's squared error on the outcome is 0.035
   for convention drawers, 0.17 for sticking drawers and 0.25 for coin
   drawers, 0.123 overall, against 0.25 with no history. D with no
   history is therefore 0.127. With the hazard scaled as stated, the
   filter's figures stay within 0.005 of these at 64 and 256 drawers,
   and the sticking drawers' reliability falls to 0.50. A convention revealed
   k steps ago still holds with probability ½ (1 + (1 − 2h)^k).
6. **The drawer game.** Enumerate [E3](#e3--the-drawer-game). Inspecting
   and then choosing correctly gives success 1 at one inspection.
   Skipping gives 0.5 at none. The preference switches at a cost of
   0.5 per inspection. A policy that remembers the mark gets 1 at
   none.
7. **The verdicts.** From exact statistics of each world, the three
   creation tests must give the table in
   [Three tests for a new item](../RESEARCH.md#three-tests-for-a-new-item)
   at the reference setting stated under it. The shares that history
   explains are 0.86, 0.21, 1, 0.31 and 0 in the table's order. With
   the previous action added to the head on float/reset the share is
   0.017 and the residual test is silent.

## E1 · Two benchmarks with published answers

Run flip and float/reset under uniformly random actions for 100,000
steps on 30 seeds. Holmes and Isbell used 10 runs of 10,000 steps.
Give every head the current observation, and vary the
[state source](../RESEARCH.md#state-constructed-or-trained). For the
item source cross the three creation tests with the four maintenance
rules. Score D for each question at every step, and the share of wrong
predictions in blocks of 100 steps as the published curves do.

What is already known:

- The rows for a constant answer, the current observation and the
  previous action, from E0.
- On flip and float/reset the actions alone fix the filter's belief.
  A move or a reset fixes the next state. A stay or a float always
  shows zero. The workshop tests whether a learner uses observations.
  The same pull can reveal either convention, depending on whether
  the drawer opened.
- Which creation test fires on which host, at the reference setting.
- That the residual test makes one item on float/reset when heads read
  the observation alone, none when they read the previous action, and
  one on flip.
- On float/reset the share of wrong predictions cannot separate any
  source that reads the previous action from the exact filter. Use D.
- The trace cell can represent flip and cannot represent float/reset
  exactly.

What the run adds:

- **Does graded recursion reach its optimum?** One item should reach
  0.0012 on float/reset. A chain of four should reach zero. The
  [pilot](../RESEARCH.md#what-a-world-this-small-can-tell-us) stalled
  near 0.0018 with the chain given. Try the plain one-step target, a
  λ-return target as in [TD(λ) networks](https://doi.org/10.1145/1102351.1102463),
  and step sizes that decay. If no rule gets below 0.0012, record that
  the last 0.002 on this benchmark is a limit of the learning rule.
  The workshop needs no chain, so M3 does not wait on this.
- **Does the online test match the reference verdicts?** Count the
  items it creates on each benchmark and compare with the counts
  above. Then lower the threshold until a chain forms on float/reset
  through the [longer questions](../RESEARCH.md#keeping-an-items-state),
  and record what it costs in items made for nothing.
- **How many steps does each source need?** Record the first
  checkpoint from which D stays under 0.004 on float/reset, twice the
  previous-action figure, and under 0.01 on flip. Holmes and Isbell
  report minimum error within 1,000 steps for their learner and cite
  one to ten million steps for learning a predictive state
  representation with the questions given. Those two numbers bracket
  what to expect from construction and from gradient training.

Binary maintenance rules cannot express a belief of 3/8. Report their D
as a reference and do not tune them toward it.

**Result with the questions given, 25 December 2026.** The run is
[bin/e1_given.ml](../bin/e1_given.ml), and its records are in
[runs/e1-given](../runs/README.md). Every head is told its question and
learns from one stream of uniformly random actions, 100,000
steps on each of 30 seeds. No head has an item or a recurrent state.
One kind of head reads the current observation alone. A second has a
cell for each pair of observation and previous action. A third adds up
a constant, the observation and the previous action. Beside each
measured D stands the D of the weights the head should settle at,
computed from the kernel by `Exact.settles` in
[lib/exact.ml](../lib/exact.ml). All figures are over the last half of
a run.

The one-step rows land on the figures of E0. D here is the mean over
first actions; for the reset question alone it is 0.0324 and 0.0021.

| Benchmark | Head reads | Wrong calls | From the kernel | D | From the kernel |
|---|---|---|---|---|---|
| flip | current observation | 0.3333 | 1/3 | 0.1667 | 1/6 |
| flip | and the previous action | 0.1110 | 1/9 | 0.0556 | 1/18 |
| float/reset | current observation | 0.1341 | 0.1340 | 0.0162 | 0.0162 |
| float/reset | and the previous action | 0.1160 | 0.1160 | 0.0010 | 0.0010 |

The two-step question is "take this action, then move left: does that
show 1?" on flip, and the same with a reset on float/reset. The table
gives D for one first action, measured with a decaying step, beside
where it settles. The settling figures are under
`# E1: two-step settling D` in [expected.txt](../reference/expected.txt).

| Question | Head reads | λ = 0 | λ = 0.5 | λ = 1 |
|---|---|---|---|---|
| flip: right, then left | current observation | 0.2503, 1/4 | 0.0628, 1/16 | 0.0004, 0 |
| flip: right, then left | and the previous action | 0.0000, 0 | 0.0000, 0 | 0.0000, 0 |
| flip: stay, then left | current observation | 0.2501, 1/4 | 0.2502, 1/4 | 0.2505, 1/4 |
| flip: stay, then left | and the previous action | 0.2501, 1/4 | 0.1250, 1/8 | 0.0838, 1/12 |
| float/reset: float, then reset | current observation | 0.0169, 0.0170 | 0.0069, 0.0068 | 0.0038, 0.0034 |
| float/reset: float, then reset | and the previous action | 0.0042, 0.0041 | 0.0033, 0.0032 | 0.0032, 0.0029 |

Four things follow.

- **The bank is built to the reference.** Each head lands where the
  kernel says it should, for every λ, to within the noise its step
  size leaves.
- **λ decides what a head without state can answer.** At λ = 0 a head
  builds its two-step answer from its own one-step answer at the
  middle step, so it is limited by what it can read there. On flip a
  head that reads the previous action knows the state after a move.
  After "stay" it does not, and at λ = 0 its answer to "stay, then
  left" is no better than a coin. At λ = 1 it learns from outcomes
  and reaches 1/12, the best its features allow. "Right, then left"
  always shows 1. A head that reads the observation alone learns that
  at λ = 1 and misses it at λ = 0. This gap is what a state source
  should close. The item rows of E1 report D at λ = 0 and at λ = 1: a
  source that closes the gap only at λ = 1 has not given the head a
  state.
- **The GQ correction can delay settling with a step of one over the
  visit count.** This step makes a one-step head on cells a running
  mean. For the two-step question on cells at λ = 0, we paired GQ with
  a head that drops the correction to the prediction weights. The two
  heads use the same trace, step sizes and stream. Over 30 seeds, on
  flip with the previous action, mean D moves from 0.11408 to 0.11118
  when the correction is removed. The kernel gives 0.11111, so the
  gap falls from 23.4 to 2.2 standard errors. With the observation
  alone on flip, deviations on either side of the kernel value partly
  cancel in the mean. The standard deviation of D across seeds is
  3.4 times as large with the correction.
  On float/reset, mean D moves from 0.02392 to 0.02467 against 0.02470
  with the observation alone, and from 0.00329 to 0.00312 against
  0.00311 with the previous action.
  [Flip table](../runs/e1-given/flip/table.txt) ·
  [Float/reset table](../runs/e1-given/float-reset/table.txt).
  The [settling series](#settling-with-a-visit-count-step) measures the
  rate of this delay.
  For GQ on the two-step questions here, use the step 0.1/(1 + n/1000).
- **λ = 1 costs variance.** With a constant step of 0.01 the head for
  "stay, then left" sits 0.0030 above its figure at λ = 1 and 0.0002
  above at λ = 0.

Answers are linear and can leave the unit interval. The largest share
outside in any head and seed is 0.57 and the largest mean distance
outside is 0.0097, both for heads with added features. No answer was
refused. At the end of the log, count a first action as refused if
any situation scored for it lacks 30 visits with that action. Where
the question went on, each distinct next situation also needs 30
pairs of consecutive steps for each action the target policy would
take there, starting from that same situation and first action.
The bank cannot see a branch until it appears in the log. The first
visit to a new continuing branch can therefore turn an answer into
a refusal until that branch has enough pairs.

[E3](#e3--the-drawer-game) tests decisions. Here blocks are
10,000 steps, so these records do not give the curves in blocks of 100
or the steps each source needs.

### Settling with a visit-count step

Use the two-step cell heads at λ = 0 on flip and float/reset.
For each of 30 fresh seeds, run the corrected and uncorrected heads
together at 10,000, 100,000 and 1,000,000 steps. The three lengths
restart from the same seed, so each shorter stream is a prefix of the
longer one. Each update uses one over the visit count for its cell.
After the final update, take the Euclidean distance from the kernel's
settled weights over the action-cell coordinates the world can reach.

For each seed and each tenfold increase in steps, a drop in distance
by a factor of 10^β gives a rate β. Report the medians and quartiles
of those rates and of the rate across both decades. Use a single
rate across the measured range when the two adjacent medians differ
by at most 0.10. The per-action table also compares the two heads'
absolute gaps from the kernel's last-half D within each seed.

In the [recorded series](../runs/e1-given/settling/table.txt), the
corrected heads settle more slowly on both worlds. The rates below
are seed medians, with the middle half of seeds in brackets.

| World | What the head reads | GQ rate | TD rate |
|---|---|---:|---:|
| Flip | Current observation | 0.256 [0.228, 0.303] | 0.506 [0.421, 0.562] |
| Flip | Observation and previous action | 0.182 [0.182, 0.183] | Outside the adjacent-decade agreement rule |
| Float/reset | Current observation | 0.260 [0.232, 0.276] | 0.401 [0.378, 0.547] |
| Float/reset | Observation and previous action | 0.227 [0.204, 0.242] | 0.450 [0.371, 0.649] |

Both flip heads that read the observation alone start at their kernel
weights of 0.5 in every cell. Their rates measure how fast the
departures caused by early updates fade.

For the flip TD head that reads the previous action, the decade rates
are 0.365 [0.221, 0.704] and 0.486 [0.108, 0.645]. The full-interval
rate is 0.448 [0.316, 0.587]. The wide spread leaves open whether the
rate changes between decades. The TD rows that meet the agreement
rule also have wide spreads.

The corrected flip head that reads the previous action has the
slowest measured rate and is still 0.135 from the settled weights
on average after a million steps. The TD head averages 0.004 at
that point. The four measured GQ rates are below the exponent 0.4
that a short calculation on two cells had suggested.

### E1 with one item

Use one item for “left, see 1” on flip and “reset, see 1” on
float/reset. Where a creation test stays silent, read the observation
alone. Where it fires, add the item. The observation-zero refinement
on float/reset applies only to the exhausted-context test. Give each
rule the same unrefined question to maintain.

- Duration starts off. A success turns it on and restarts the timer.
  A failure turns it off. Measure each completed period from the first
  success in a run to the next failure. Switch off when the steps
  since the latest success reach the mean period, one step at first.
- Predicted starts off. A host activation sets the bit to its outcome.
  Count these outcomes by the action immediately before the activation.
  After 30 examples an action with at least 90% successes sets the bit
  on and one with at most 10% sets it off. Otherwise hold it.
- Graded starts at 0.5. Each action and observation pair has an
  offset starting at 0.5 and a slope starting at zero.
- The trace cell starts at zero. It has one channel and one input
  indicator per action and observation pair.

For support, match the full feature vector on the baselines. For all
four item sources match the observation alone, since a learned value
can change at every visit. This tests coverage of the observations,
leaving coverage of particular item values open.

At a host activation, fit the graded prediction or the cell output
to the observed bit. Then advance with the updated weights. The bank
reads the same item for both questions and both λ values. Use
0.1/(1 + n/1000) for the bank and graded item, counting updates
from one. For the cell use 0.3/(1 + n/1000). On development seeds
31 to 33 the mean last-half D of the item across both worlds was
0.02821, 0.00593 and 0.00209 for initial steps 0.03, 0.1 and 0.3
([development runs](../runs/e1-items/development.json)).
D fell at each increase on all six streams. The chosen step was
the largest tried, so the gap between the cell and the other
sources may depend on that choice.
The [wider grid](#e1-with-bracketed-cell-steps) tests this on float/reset.

Keep the E1 stream length and seeds 1 to 30. Score all actions at each
step. Save means in blocks of 10,000 and the share of wrong calls in
blocks of 100. The one-step trace inherits nothing and the correction
is zero, so one run of that head gives both λ rows.

**Results.** The tables for [flip](../runs/e1-items/flip/table.txt)
and [float/reset](../runs/e1-items/float-reset/table.txt) give the
last half of each run, averaged over 30 seeds. Here D is for one
first action. The host column is the one-step head on left or reset.
The longer question is “stay, then left” or “float, then reset”.
Wrong calls cover all actions taken. Every head reads the observation.

| World | Also reads | Wrong calls | Host D, both λ | Longer D, λ = 0 | Longer D, λ = 1 |
|---|---|---|---|---|---|
| flip | nothing | 0.3332 | 0.250157 | 0.250062 | 0.250522 |
| flip | previous action | 0.1115 | 0.083457 | 0.250061 | 0.083841 |
| flip | duration | 0.3133 | 0.248681 | 0.249066 | 0.249204 |
| flip | predicted | 0.1694 | 0.150185 | 0.179372 | 0.150718 |
| flip | graded | 0 | < 0.000001 | 0.000005 | < 0.000001 |
| flip | trace cell | 0 | 0.000788 | 0.001979 | 0.000792 |
| float/reset | nothing | 0.1341 | 0.032575 | 0.016943 | 0.003786 |
| float/reset | previous action | 0.1161 | 0.002162 | 0.004190 | 0.003226 |
| float/reset | duration | 0.1221 | 0.021997 | 0.023155 | 0.003900 |
| float/reset | predicted | 0.1213 | 0.021483 | 0.023269 | 0.003858 |
| float/reset | graded | 0.1161 | 0.001893 | 0.003138 | 0.003102 |
| float/reset | trace cell | 0.1170 | 0.002848 | 0.003327 | 0.003086 |

Both binary rules miss the previous-action head on both hosts.
On flip graded recursion and the trace cell make no wrong calls in the last half,
against the published 0.020 with invented items over a different
run length. They still differ on “stay, then left” at λ = 0.
The graded head often crosses the unit interval by very little.
For the one-step head on flip the share outside is 0.8333 and the
mean distance outside is below 0.000001.

On float/reset every item head makes fewer wrong calls than the
published 0.134 and 0.136 for the schema learner. Only the graded
head improves on the previous action in reset D. Its item alone
reaches 0.001551, and the head that reads it reaches 0.001893.
They miss the 0.0012 target by 0.000351 and 0.000693 respectively.
On [seed 1](../runs/e1-items/float-reset/seed-1/blocks.csv), from
the block starting at step 50,000 to the one starting at 90,000,
item D fell from 0.00258 to 0.00131 and reset head D from 0.00263
to 0.00156. The [longer run](#e1-with-chains) measures how much further it falls.

A small gap between the two λ columns need not mean an accurate
answer. On flip, duration gives nearly equal errors near 0.25.

### E1 with chains

The [settings](../runs/e1-chain/settings.json) use seeds 1 to 30.
Each source sees the same 100,000 steps per seed as in E1 with one
item. For supplied items on float/reset, extend each stream to
1,500,000 steps. D below is on reset, or left on flip. Score the
item itself separately from the head that reads it.

#### Can a supplied chain beat one item?

Let r ask whether a reset shows 1. The next three items ask the same
after one, two or three floats. Call these fr, ffr and fffr. Each
action and observation pair has a matrix and an offset. Start the
entries at zero and the offsets and items at 0.5. Compute all targets
from the old weights, fit, then advance with the new ones.

A reset trains r on its outcome. A float trains each longer prediction
on the next value of its shorter neighbour. At λ above zero an error
also trains earlier predictions whose actions matched. Multiply the
weight by 2λ for each such step back. The 2 accounts for seeing the
required continuation only half the time. A deviation cuts the trace.
Use either 0.005 or 0.1/(1 + n/1000), counting first-action matches
from one per row. The bank still uses the decaying step per transition.

A **resting point** has zero mean update at fixed weights. After a
reset set the item to 1. After a float fit the reset probability to
an offset plus the previous item times a slope. At rest the same
coefficients must generate those previous values. Solving this
regression gives offset 0.352, slope 0.153 and D of 0.001224.
The update treats the old value as fixed, so this differs from the
minimum of 0.001205864676. Both round to 0.0012. At λ = 0 the longer
items can simply repeat this affine map one more time each. Their
targets then match exactly and their values add no independent
regressor to r. The [kernel checks](../test/test_chain.ml) also
verify that the exact chain is at rest for all three λ values.
Neither calculation tells us which solution learning will find.

The [original pilot](../runs/e1-chain/pilot.txt) uses a shared reset
constant, zero initial weights, a different random stream and the
old weights to advance. On seed 0 the four-item run at 0.005 ends
at 0.00187. Its [replication](../runs/e1-chain/pilot-summary.txt)
averages 0.00186472 over the last 300,000 steps, down 0.000017
from the previous block with a standard error of 0.000011 on the
change. This confirms the scale of the pilot. Both round to 0.0019 at four decimal places. The same step gives 0.00177427 for one item.
At 0.02 the chain ends at 0.00291041 and is still improving.

Here are last-half means for the [E1 run](../runs/e1-chain/float-reset.txt)
and its [extension](../runs/e1-chain/long.txt). The fixed-step column
uses 0.005. The other three use decay.

| Items | λ | Item, 100k | Item, 1.5M | Head, 1.5M | Fixed item, 1.5M |
|---|---|---|---|---|---|
| 1 | 0 | 0.001551 | 0.00125043 | 0.001270 | 0.001775 |
| 4 | 0 | 0.001599 | 0.001253 | 0.001265 | 0.001853 |
| 4 | 0.5 | 0.001944 | 0.001518 | 0.001586 | 0.001648 |
| 4 | 1 | 0.001892 | 0.000938 | 0.001025 | 0.001644 |

One item narrowly misses 0.0012 at four decimal places over the last
half. It reaches that precision in the final 50,000 steps at 0.001237.
Only λ = 1 with decay beats 0.0012 with four items. Seed 12 diverged
at step 331 in this arm. All 29 others beat it, with mean item D
0.00093750 and standard error 0.000020. The decay entries in that
row are for those 29. No rule reaches zero.

#### What gets created?

Check every 1,000 steps. Use at least 512 activations for the count
tests. Use the last 512 completed matches for both host reliability
and the residual share. At the start of a question save the head and
residual predictions. Score both before training on the observed
final bit. Discard partial matches on a deviation. The head sees
the observation and live items. History includes the last result,
elapsed steps divided by 16 and capped at one (one before the first
result), previous action, and moving averages of action and pair
indicators with retention 0.5 and 0.9. Both fits use the decaying
step per match divided by the larger of one and the squared length
of their input.

On the designated hosts the tests match every reference verdict on
all 30 seeds. On [flip](../runs/e1-chain/flip-verdicts.csv) only local
consistency stays silent. On [float/reset](../runs/e1-chain/float-reset-verdicts.csv)
all three fire. Exhausted context needs the observation-zero
refinement. The residual test stays silent with previous-action cells.

For growth, start with every action. Give the highest passing share
one item, breaking ties by action sequence in world order. Retire
its question and propose each action followed by it, up to length
five. Restart candidate fits and evidence with the new features.
Count matches from the first prediction. The first window therefore
includes the time the new head takes to learn. A residual predictor
can improve on a head still learning even for a constant outcome.
Keep at most 12 items. Reserve zero slots and use 0.005 for the head
and graded items at λ = 0 so late additions still learn. A control
stops at one item.

With exact answers to the shorter questions as features alongside
the observation, the filter explains shares 0.00958, 0.000322 and
0.000009 for fr, ffr and fffr. These [regressions](../reference/float_reset.py)
give a scale for the sweep. The last question matches only one
sequence in 16 on average. A 512-example window can easily give a
misleading share.

Count a creation as redundant if a constant plus a linear combination
of earlier questions already gives its exact answer. Check this by
the rank of the answers over hidden states. Reachable beliefs span
those states in both worlds. The learner never sees this check.

| Share required | Float/reset items | Redundant | Seeds with fr | Seeds with fffr | Flip items | Redundant |
|---|---|---|---|---|---|---|
| 0.1 | 30 | 0 | 0 | 0 | 200 | 170 |
| 0.01 | 60 | 0 | 30 | 0 | 206 | 176 |
| 0.001 | 84 | 1 | 30 | 1 | 206 | 176 |
| 0 | 86 | 2 | 30 | 1 | 206 | 176 |
| −0.1 control | 330 | 210 | 30 | 30 | 210 | 180 |

Totals cover 30 seeds. At 0.001 only [seed 9](../runs/e1-chain/float-reset-events.csv)
completes the chain, at 97,000 steps. Reset head D **rises** by
0.000061 from the reference setting. Only the negative control
completes it reliably. It accepts predictors that lose to predicting
zero error, and spends seven items per seed for no extra information.

The timing matters. On [flip](../runs/e1-chain/flip-events.csv) at
0.1, 80 of the 170 redundant items ask about three or more actions.
All 80 pass after 512 to 543 matches. Their windows start within
the first 32 matches after a restart. The other 90 pass within
887 matches, while the items they read may still be learning.
These counts include start-up effects. The run cannot isolate the
cost of letting hosts compete.

On [float/reset](../runs/e1-chain/float-reset-events.csv) at 0.001,
the 54 questions about two or more actions pass after 1,891 to 10,586
matches. Their windows exclude the first 512 matches. In the negative
control, 188 of the 300 such questions pass within 543 matches. That
count shares the start-up problem on flip.

#### How much of creation is start-up?

A new test can pass while its own predictions are still poor.
Waiting also gives earlier items time to learn and leaves fewer
chances to create another. To separate these effects, compare
three changes to the frozen test.

- **Discard** trains both predictors for 128 or 512 matches after
  each restart. Only then can a prediction enter the 512-match window.
- **Delayed** waits just as long and observes the same history,
  but starts fitting only on the predictions that count.
- **Carry** trains for the same period once per new question. On a
  creation, surviving questions keep both fits and the step count.
  Give the new input weight zero. Finish any warm-up still due.

Every creation clears the window and unfinished sequences. A match
that starts during warm-up and ends after it stays out of the window.
The [settings](../runs/e1-startup/settings.json) use seeds 31 to 33
for development and 101 to 130 for confirmation. Every arm sees the
same 100,000 steps within a world and seed.

At share 0.1 on [flip](../runs/e1-startup/flip-confirmation.txt),
all 30 runs of each arm add one independent item and reach the
accuracy threshold. T is the median time to sustained accuracy
(see the next section). Matches are the mean for a winner since the last
creation or the start of the run.

| Rule | Redundant | Of length ≥ 3 | Matches | T |
|---|---|---|---|---|
| Frozen | 177 | 87 | 594 | 12,000 |
| Delayed 128 | 141 | 51 | 694 | 12,000 |
| Discard 128 | 88 | 0 | 754 | 12,000 |
| Carry 128 | 90 | 0 | 613 | 12,000 |
| Delayed 512 | 99 | 28 | 1,180 | 15,000 |
| Discard 512 | 60 | 0 | 1,200 | 15,000 |
| Carry 512 | 77 | 0 | 866 | 14,000 |

Of the 177 redundant items, waiting 128 matches removes 36.
Training during that wait removes another **53** (1.77 per seed,
standard error 0.16). **88** remain under competition. At 512
matches the split is 78, 39 and 60. These are net changes. Different
winners change which paths can compete later. Even after warm-up,
the items they read may still be learning and windows are noisy.
Only 15 of the 88 redundant wins had another passing candidate at
that check. The split cannot assign a cause to each win.

On [float/reset](../runs/e1-startup/float-reset-confirmation.txt)
at 0.1, every rule gives 30 useful items, none redundant and median
T of 80,000 with 29 arrivals. At 0.001 the frozen rule gives 77
useful and three redundant items. Discard 128 gives 78 and three.
Carry 128 gives 78 and five and raises median T from 86,000 to
88,000, still with 29 arrivals. At −0.1 the drop from 210 redundant
items to 120 with Discard 512 is already present in the delayed
control. Training during that wait gives no further net reduction.
Carry 128 still gives 210 redundant items at −0.1, against 179 for
Discard 128. Carry 512 gives 180 against 120 for Discard 512.

**Use Carry 128 for the workshop residual test**, serial and
parallel. At the reference share it removes all long redundant
questions on flip at unchanged median T. It needs at least 640 matches
for a new host and 512 for a warmed survivor. Discard 128 costs 640
each time, Discard 512 costs 1,024. At 64 drawers, each of 128
handles gets 32,768 matches in expectation. At that rate there is
room for about 64 frozen windows, 63 after one warm-up of 128,
51 with repeated warm-ups of 128 or 32 with repeated warm-ups of
512. Actual counts depend on sampling and check times.

A warmed survivor starts counting evidence while it learns the
new weight from zero at its decayed step. Discard excludes the
first training matches of that adjustment. The comparison does
not isolate the effect of the step count or test how slowly a
long-lived workshop head will take up a new item.

A [later run](../runs/e1-clock/settings.json) isolates it. Restart 128
is Carry 128 with one change. After each creation the step of the
surviving fits starts again. At −0.1 on float/reset it gives 210
redundant items, just as Carry does, against 179 for Discard. That
holds on [these seeds](../runs/e1-clock/float-reset-hint.txt) and on
the [fresh seeds](../runs/e1-clock/float-reset-fresh.txt) 131 to 160.
So the shrunken step is not why Carry makes more at that share. The
wait is. Carry fills a window of 512 matches where Discard needs 640,
and Delayed 128, which only waits as long as Discard, also gives 179.

At 0.001 the step does change a few creations. On these seeds Restart
makes two redundant items fewer. On the fresh ones it makes one fewer,
and also 77 useful items against 79. On two streams Carry adds the
useful question ffr late, after 7,462 and 9,659 fits, and Restart never
does. At 0.1 and 0.01, and on [flip](../runs/e1-clock/flip-fresh.txt)
at every share, both make the same numbers of items. The
[workshop](#should-a-waiting-candidates-step-start-again) is where the
step matters most.

Only serial growth was measured here. In parallel, choose all
winners before changing features, extend the surviving heads by one
zero per winner and clear evidence once for the whole group. The
match cost is shared. Several hosts of one cause can still pass
together before any new item has had a chance to explain the others.

#### How many steps?

T is the end of the first 1,000-step block from which every block
stays strictly below 0.01 on left or 0.004 on reset. Give the median
among arrivals and the number arriving out of 30. The full tables
for [flip](../runs/e1-chain/flip.txt) and [float/reset](../runs/e1-chain/float-reset.txt)
also give quartiles, every test and maintenance pairing, and T for
D averaged over actions. The fixed traces use the same moving
averages as history. The oracle adds the filter belief. The GRU has
one channel and learns from the host like the trace cell, looking
back eight steps. On [development seeds](../runs/e1-chain/development.json)
31 to 33, initial steps 0.03, 0.1 and 0.3 gave mean last-half GRU
item D of 0.02279, 0.00507 and 0.00199. This comparison uses 0.3.
The [next comparison](#e1-with-bracketed-cell-steps) also tries larger steps.

| Source | Flip T (arrivals) | Float/reset T (arrivals) |
|---|---|---|
| Observation, fixed traces, duration or predicted | — (0) | — (0) |
| Previous action | — (0) | 5,000 (30) |
| Graded, supplied | 2,000 (30) | 34,500 (30) |
| Graded, designated residual test | 5,000 (30) | 49,500 (30) |
| Graded, all hosts at 0.1 | 12,000 (30) | 82,000 (29) |
| Trace cell | 4,000 (30) | 75,000 (29) |
| GRU | 4,000 (30) | 76,000 (30) |
| Oracle | 1,000 (30) | 3,000 (30) |

The previous action beats the learned sources to the reset threshold
but misses the flip threshold every time. The all-host comparison
changes the step schedule as well as the questions.

#### E1 with bracketed cell steps

Both cells chose the largest step in the first comparison. In a
[new series](../runs/e1-cells/settings.json), try 14 initial steps
from 0.03 to 3.6 on the same development seeds, 31 to 33. Keep
the decay and the head fixed. Choose the lowest mean item D over
the last 50,000 steps. As before, give flip and float/reset equal
weight. Also make a second choice on float/reset alone. Flip keeps
improving as the step grows, so the two choices can differ.

Each row shows the steps on either side of the minimum and the
[development means](../runs/e1-cells/development.txt) in the same order.

| Cell | Worlds | Initial steps | Item D |
|---|---|---|---|
| Trace | Both | 0.45, **0.6**, 0.75 | 0.0017781, **0.0017066**, 0.0017279 |
| GRU | Both | 1.05, **1.2**, 1.8 | 0.0011365, **0.0011245**, 0.0011521 |
| Trace | Float/reset | 0.2, **0.3**, 0.375 | 0.0025247, **0.0024032**, 0.0024204 |
| GRU | Float/reset | 0.75, **0.9**, 1.05 | 0.0018770, **0.0018553**, 0.0018683 |

The GRU minimum across both worlds is shallow. On the three
development seeds, mean D at 1.05 and 1.8 is only 1.1% and 2.5%
above the mean at 1.2. Of these three steps, seed 31 favours
1.05, seed 32 favours 1.8 and seed 33 favours 1.2.

On [fresh seeds 39001 to 39030](../runs/e1-cells/table.txt), run
all choices and the original step on the same 100,000 float/reset
steps per seed. Supply each item from the start. Use T as above,
with reset head D strictly below 0.004. Divide each median among
arrivals by the graded median. For the spread, divide the two times
on each seed where both arrived and give the middle half of those
ratios. The two summaries can have different centres.

| Source | Step | Arrivals | Median T | Ratio of medians | Paired ratios, middle half |
|---|---|---|---|---|---|
| Graded | 0.1 | 30 | 36,500 | 1.00 | 1.00–1.00 |
| Trace | 0.3 | 28 | 83,000 | 2.27 | 1.41–3.55 |
| Trace | 0.6 | 28 | 92,500 | 2.53 | 1.70–4.15 |
| GRU | 0.3 | 28 | 83,000 | 2.27 | 1.55–3.27 |
| GRU | 0.9 | 29 | 60,000 | 1.64 | 1.02–2.12 |
| GRU | 1.2 | 27 | 69,000 | 1.89 | 1.01–2.43 |

The graded item still arrives sooner by the median. The ratio of
medians stays above two for the trace cell and falls below two
for the GRU under either choice. On individual seeds the GRU
at 1.2 takes more than twice as long on 11 of 30 and misses on
three others. At 0.9 it takes more than twice as long on eight
and misses on one.

On [39006](../runs/e1-cells/float-reset-39006.json) and
[39011](../runs/e1-cells/float-reset-39011.json) the GRU at 1.2 has
unusually high errors. Its last-half reset
head D is 0.02336 and 0.03227. Including every seed, that mean is
0.004071 at 1.2 and 0.002391 at 0.9. The factor-of-two decision
in [Q1](../RESEARCH.md#what-cannot-be-derived) still needs the
workshop comparison at all three sizes.

## E2 · The workshop

### The world

N drawers stand in a row. Each step the agent picks a drawer and pulls
its left or right handle, and sees whether it opened. There are 2N
actions and one observed bit. Every drawer carries a fixed visible
mark, red or blue. Half the drawers follow a convention, a quarter
stick and a quarter are coins.

- **Convention drawers** come in groups of four with two of each mark.
  A group shares a hidden bit b. With red=0, blue=1, left=0 and
  right=1, the handle that opens is the mark XOR b. After every step
  each group's bit flips with probability h.
- **Sticking drawers** open on either handle when armed. A pull
  disarms the drawer. After every step a disarmed drawer re-arms with
  probability 1/N.
- **Coin drawers** open on either handle with probability one half.

Set h = 0.16/N, so 0.01 at 16 drawers. For a group of G drawers in
place of four use h = 0.04 G/N, which keeps the steps between pulls of
a group in the same proportion to the life of its bit. Behaviour is
uniform over the 2N actions unless stated. Run sizes 16, 64 and 256,
for 65,536 × N steps. All three kinds are about 50% reliable. Only
their history tells them apart.

The exact filter is short. For a convention group it holds the bit seen
at the group's last pull and the k steps since. For any drawer of the
group it gives ½ (1 + (1 − 2h)^k) to the handle that bit selects, and
one half before the group's first pull. For a sticking drawer it gives
1 − (1 − 1/N)^g after g steps since its last pull, and 1 before the
first. For a coin it gives one half. The hidden causes number N/8
conventions and N/4 sticking drawers: 6, 24 and 96 at the three sizes.

### Heads, sources and budgets

Pose one question per action, "pull this handle, see it open". Each
head is linear in a bias and the state source. Give the item source a
cap of N/2 items and the recurrent sources a width of N/2. The item
recursion keeps an offset and one coefficient for each item and each
pair of action and observation, 4N pairs in all. At 256 drawers that
is 262,144 weights. Full matrices over the items would take 17
million. Record parameter counts for every source, since they differ.

Use [Carry 128](#how-much-of-creation-is-start-up) for the residual
test in both variants. Check for new items every 1,000 steps.
In the serial variant create at most one, at the host with the best
score. In the parallel variant create one at every host that passes.
The residual test holds its own weights, one row per host over the
history features. At 256 drawers that is about 1.8 million weights.
Report this cost with the results, because it grows with the square
of the world.

### Q1 · Steps to the filter

Evaluate D over all 2N questions on a block of 10,000 steps at
checkpoints that double from 1,000. Let δ be 5% of the exact
no-history D at that size: 0.0063 at 16 drawers and 0.0064 at 64 and
256. T is the first checkpoint from which D stays under δ. Use
30 seeds per arm at 16 and 64 drawers and 10 at 256. Report the median
of log T with an interval over seeds, and the number of runs that never
arrive. Compare the item source under the residual test and graded
recursion with the trace cell and the GRU. The oracle source measures
how long the heads alone take. Fixed traces show what a hand-chosen
history buys.

Use the [stage 1 rule](#stage-1--frozen-comparison-at-16-and-64-drawers)
to judge keeping and finding items separately at each size.

### Q2 · Items per cause

Across the three sizes hosts and causes grow in step, so those runs
cannot say which of the two the item count follows. Fix 64 drawers and
vary the convention group size over 2, 4, 8 and 16. The hosts stay at
128. The causes fall from 32 to 18. Raise the cap to one item per host
for these runs. Record three counts: items alive at the end, creations
the test asked for, and creations a cap refused.

Run the three creation tests, a control that picks hosts at random
among those with reliability between 0.1 and 0.9, and the same control
with pruning: at the cap, remove the item whose mean absolute
contribution to the heads that read it is smallest. That last arm is
[generate-and-test](https://arxiv.org/abs/2210.14361) in miniature and
runs at a cap of N/2. Run each in the serial and the parallel variant.

With exact statistics the serial residual test makes one item per
cause and stops, because an item for one drawer of a group explains
the residual of the other three. Online, several hosts of a group pass
before the first item has been learned. Whether the count then follows
causes or hosts is the open part. Report the count, the final D, and T
for each arm. Exhausted context should spend items on coins. Local
consistency should make none for sticking drawers. Both are checks.

### Stage 1 · Frozen comparison at 16 and 64 drawers

**[Maintainer decision](https://github.com/lukstafi/deep-schema/issues/20#issuecomment-8119139971).**
Judge keeping and finding items separately at each size. To test
keeping, supply one item per hidden cause. If most seeds of either
trained cell reach the target and most seeds of the supplied items
miss, keeping fails. If most seeds of all three miss, there is no
verdict. Judge finding only where the supplied items succeed.
Elsewhere it stays undecided whatever the discovered items do.
Dropping items altogether still requires the 256-drawer study.

**Details set by the wave coordinator before confirmation.** The
[recorded rule](../runs/e2/settings.json) uses sustained arrival on
the doubling grid. Most means more than 15 of 30 seeds. Take medians
of T among arrivals only and give both arrival counts with each
comparison.

- If most supplied seeds arrive, keeping fails if either cell also
  arrives on most seeds with a median T at most twice that of the
  supplied items. Keeping holds if neither cell arrives on most seeds.
- Where most supplied seeds arrive, compare parallel residual
  discovery with supply. Finding fails if most discovery seeds miss
  or its median T exceeds twice the supplied median.
- Report discovered items against both cells too. That comparison
  alone decides nothing.

Each supplied item and preceding action–outcome pair gets about
512 labels at 16 drawers and 128 at 64. A handle gets about 32,768
pulls, split over 4N preceding pairs. Fewer labels could make
keeping harder. This comparison cannot isolate that effect.

Use seeds **20101 to 20130** for every arm. Pair arms by seed and
layout. Start sticking drawers armed. Take one unscored pull for
history, including that handle's outcome and age. Then take
1,048,576 or 4,194,304 uniform pulls respectively.
Run the following command from the checkout root. It can resume
after interruption. Keep the generated streams, including failed
runs. The five layouts take 17,825,797 bytes per seed, about
535 MB for the 30 seeds before compression, plus the arm records.

```sh
opam exec -- nice -n 15 sh runs/e2/regenerate.sh --phase confirmation --workers 4 --resume
```

**Q1.** Use groups of four. Compare seven sources.

- Create graded items by the residual test, in parallel as the main
  arm and serially to measure the cost of waiting. Cap both at N/2.
- Supply one graded item per cause from the start. Give it the
  first handle of its group or sticking drawer. Only its identity
  is given. It has to learn the same recursion as a discovered item.
- Give the trace cell and the GRU N/2 channels each. Encode each
  action and outcome together as one of 4N inputs. This lets the
  meaning of an outcome depend on the handle. The [memory
  example](ocannl.md) counts separate action and observation inputs.
- Give the fixed traces moving averages of the action and of the
  pair at retentions 0.5 and 0.9. Give the oracle one exact belief
  per hidden cause. It still has to learn its readouts.

**Q2.** Run all five creation rules, serially and in parallel, at 16
drawers with groups of four and at 64 with groups of 2, 4, 8 and 16.
Keep up to 2N items, except for random creation with pruning at N/2.
A host here is a single handle. Check inactive hosts every 1,000 steps.

- For the residual test, use the [E1 history](#what-gets-created),
  including the age capped at 16 steps. Fit a bias and the live items
  for each host. Require share 0.1 over 512 eligible matches after
  128 warm-up matches. Choose all winners before changing any inputs.
  Keep both fits and the match clock of every survivor. Give each
  added input zero weight and restart evidence once for the group.
  Keep Carry's fit clock to test the E1 rule unchanged. Development
  did not compare restarting that clock. A change in coverage
  alone would not separate the clock from the history limit.
- For the other rules use cumulative counts from 512 trials on,
  with reliability from 0.1 through 0.9. Local consistency needs a
  gain of 0.2 following a success on that same handle at its last
  trial within 2N steps. Exhausted context requires that
  no observed bit value with support raises reliability to 1.2
  times the overall rate. Rank by residual share, local gain or distance below
  the ratio limit. Break ties by handle.
- The random rules propose one eligible inactive host uniformly
  in serial mode. In parallel propose each independently with
  probability 1,000/(512 × 2N) per check, a mean wait of one evidence
  window. Order proposals at random. Without pruning the pool can
  run out early. Once exhausted, its size determines the count.
  Compare D and T as well.
- With pruning, an incumbent needs 512 training labels before
  replacement. Take the absolute value of the product of the head
  weight and item value before updating. Average over heads and
  steps since admission. Replace the lowest scores first, breaking
  ties by slot.
  Choose victims among incumbents only. Refuse excess proposals.
  Clear the slot and its readout weights. An evicted host can be
  proposed again at the next check.

In serial mode, other passes at a check with one admission are
deferred. At a full refusing cap count every pass again at every
check. Report distinct hosts beside these repeated requests and
refusals.

#### Steps chosen on the workshop

Read each answer before training. Start at 0.5. A host outcome trains
the offset and slope that produced the item's preceding prediction.
Start these at 0.5 and zero. Only the chosen readout learns, with
step 0.1/(1 + n/1,000) divided by the larger of one and its squared
input length. Count pulls of this handle, including the current one.
Use the same decay without length scaling for each item's coefficients,
starting at 0.15 for 16 drawers and 0.1 for 64. Count labels for
that item and preceding pair only.

On [development seeds 20031 to 20033](../runs/e2/selection.json),
choose the clocks at initial step 0.1, with constant 0.005 as a
control. Average D over the oracle, supplied items and a late introduction
of supplied items. In the last arm add alternate hosts from the
supplied list a quarter and halfway through. Count all questions
every 100 steps throughout the second half. Counting transitions
for both steps gave 0.09001 and 0.11935 at the two sizes. Counting
handle visits and item labels gave 0.06026 and 0.08443. Counting
handle visits and labels per pair gave **0.02849 and 0.08403**,
the lowest means among six schedules.

With the clocks fixed, choose one initial item step for all item
arms at each size. Give equal weight to supplied and late items
on the three full streams. Exclude the oracle. For items and cells
require a finite minimum with strictly higher finite means on both
sides. A step with any failed run cannot win or bound the minimum.

| Drawers | Item steps | Mean D in the same order |
|---|---|---|
| 16 | 0.1, **0.15**, 0.2 | 0.042591, **0.038272**, 0.039512 |
| 64 | 0.06, **0.1**, 0.15 | 0.125322, **0.125317**, 0.125489 |

At 16 drawers all three seeds chose 0.15. Against 0.1, late items
improved from 0.06272 to 0.05212 while supplied items slipped from
0.02246 to 0.02443. At 64 the minimum was shallow. One seed chose
0.06 and two chose 0.1. Even the best step for supplied items alone
gave 0.12418 at 0.06. A larger step did not rescue them.

Train the cells from the observed error through the old readout
weights. Use the trace sensitivity or eight GRU steps. Decay the
initial step by the same factor, with n equal to transitions divided
by 2N, the mean pulls per handle. Use the same sampling stride on
prefixes of 262,144 and 524,288 steps respectively.

| Drawers | Cell | Initial steps | Mean D in the same order |
|---|---|---|---|
| 16 | Trace | 1, **3**, 6 | 0.012632, **0.006137**, 0.006834 |
| 16 | GRU | 0.3, **1**, 3 | 0.018676, **0.015394**, 0.019380 |
| 64 | Trace | 12, **24**, 36 | 0.030492, **0.028739**, 0.037672 |
| 64 | GRU | 0.03, **0.1**, 0.3 | 0.123672, **0.098985**, 0.110450 |

At 16 drawers the three seeds favoured trace steps 3, 6 and 12
respectively. All agreed on the other three choices. These are
prefix comparisons. Only seed 20031 ran every arm at full length.

#### What to report

After each checkpoint score the next 10,000 steps online over all
handles. Overlapping blocks share answers. Start at 1,000 and double
while a whole block fits. Also compute T separately on the finer
grid of 1,000 × 2^(j/4), rounded to the nearest step for integers
j from zero. Every fourth checkpoint gives the original grid.
The finer grid distinguishes ratios close to two. Require every
remaining block in the chosen grid to pass strictly. Use the
[pinned fractions](../reference/expected.txt) for 16 and 64.
Hold the four-drawer-group threshold fixed across the 64-drawer
group sweep. Report the last 10,000 steps as final D separately.

| Table | For each size, layout and arm |
|---|---|
| Arrival, both grids | Attempts, arrivals, failures, majority arriving, median and middle half of T and natural log T among arrivals, final D |
| Paired comparisons | Each cell against supplied items and each discovery variant, both arrival counts, ratio of medians, joint count and middle half of within-seed ratios |
| Growth | Alive, requested, admitted, deferred, refused, evicted, distinct requesting and refused hosts, seeds and checks full or refusing, coin and sticking admissions, causes covered and duplicates |
| Causes | First coverage, first simultaneous coverage of all causes, surviving hosts, item D and head D |
| Costs | Readout, source, auxiliary and test weights, updates, test fits, processor seconds, throughput and peak heap |

Leave missing times and undefined ratios blank. The [development
tables](../runs/e2/development/table.csv) show why. On seed 20031
the trace cell and GRU arrived on the doubling grid at 256,000
and 1,024,000 steps at 16 drawers. Neither arrived at 64. No
Q1 item arm arrived at either size, so all paired ratios are
undefined. At 64, final D for the two cells was 0.01135 and
0.04042 respectively. Supplying all 24 causes gave 0.12388,
close to the constant baseline of
0.12811. Oracle beliefs gave 0.00127. One seed cannot settle the
comparison.

At 16 drawers parallel Q1 discovery filled eight slots and refused
9,540 of 9,548 requests. The refusals came from 16 handles.
It covered both conventions and no sticking drawers. Raising
the cap to 32 in Q2 let the same test cover all six causes.

At 64 drawers parallel Q1 discovery filled 32 slots and refused
87,663 of 87,695 requests. The refusals came from 32 handles.
It covered all eight conventions and none of the 16 sticking
drawers. Raising the cap to 128 in Q2 gave the same coverage.
The cap alone cannot explain the misses.

Parallel Q2 residual growth at 64 admitted exactly the 64
convention handles in each layout. Across both modes and four
layouts it found just one sticking drawer in 128 opportunities,
in serial mode with groups of 16. None of these eight runs filled
the cap. With groups of two, all 32 sticking handles ended the parallel run
with full windows and shares of 0.030 to 0.076, below 0.1.

The E1 history stops counting age at 16 steps and its slowest
average retains 0.9 per step. A sticking drawer takes 64 steps
on average to re-arm here. Keep that history fixed to test how
well the same rule transfers. Sticking causes were almost out of
reach in development. Q1 cannot say whether a longer history
would find them. If this pattern holds, Q2 measures how many
copies of a convention the rule makes, with little evidence on
how item counts track the whole set of causes.

#### Confirmation budget

The [full development runs](../runs/e2/development/resources.csv)
used float64 OCaml on macbook-pro. For 30 seeds the projection is
**52.85 core-hours**, or **66.06** with a quarter added. Keep
every group size and all 30 seeds. The short pilot spent a larger
fraction of its time reading all the heads for scoring.

| Work | Processor seconds on seed 20031 | Core-hours for 30 seeds |
|---|---:|---:|
| Q1 at 16 | 94.07 | 0.78 |
| Q1 at 64 | 4,284.54 | 35.70 |
| Q2 at 16 | 32.35 | 0.27 |
| Q2 at 64, all four groups | 1,925.87 | 16.05 |
| Stream generation | 4.82 | 0.04 |

#### Stage 1 results

All 30 seeds finished every arm. After seed 20101 the coordinator
stopped the first run to keep four processes busy while the slower
cells trained. Four copies took every fourth seed up to 20130,
starting at 20102, 20103, 20104 and 20105, with one worker each.
The frozen command then resumed over all seeds and wrote the tables.
Only the schedule of jobs changed. The code, seeds, settings and
decision rule stayed fixed.

**Q1.** Each entry gives arrivals out of 30 and median T in steps
among arrivals on the doubling grid. A dash means no median.

| Drawers | Supplied | Trace cell | GRU | Parallel discovery | Keeping | Finding |
|---|---|---|---|---|---|---|
| 16 | 0/30, — | 30/30, 256,000 | 23/30, 1,024,000 | 0/30, — | Fails | Undecided |
| 64 | 0/30, — | 0/30, — | 0/30, — | 0/30, — | No verdict | Undecided |

At 16 drawers either trained cell suffices to show that keeping
fails. At 64 neither cell reaches the target on any seed. Finding
stays undecided at both sizes because even the supplied items
miss. The rule draws no conclusion across all sizes. A
[second series](#do-the-verdicts-change-on-fresh-streams) later put a
changed learner to the same rule on fresh streams.

The [arrival and growth table](../runs/e2/confirmation/table.csv)
gives both grids, the spread of T and log T, and mean final D.
The finer grid leaves the counts unchanged. At 16 the trace cell
and GRU then have medians of 181,019 and 608,874 steps. On the
doubling grid 13 of the GRU's 23 arrivals come at the last check,
1,024,000 steps, so each rests on a single passing block. Serial
discovery and fixed traces never arrive at either size. With no
item arrivals, all [cell to item comparisons](../runs/e2/confirmation/ratios.csv)
have zero joint arrivals and no time ratio on either grid.

At 16 drawers mean final D is 0.02309 for supplied items, about
3.6 times the target of 0.00634, against 0.00084 for the trace cell
and 0.00431 for the GRU.

With exact beliefs the heads reach the target on 30/30 seeds at
each size. Their doubling medians are 32,000 and 512,000 steps.
At 64 their final D averages 0.00126. The trace cell gives 0.01475,
the GRU 0.04113 and supplied items 0.12429, close to the constant
answer's 0.12830.

**Q2.** No creation rule arrives on either grid. Raising the cap
at 16 drawers lets parallel residual discovery cover all six
causes on every seed. It keeps 24 items, including both handles of
every sticking drawer. At the Q1 cap of eight it covers only 28
of the 120 sticking drawers across seeds.

At 64 drawers the 128 handles stay fixed. Here are mean final
item counts at the raised cap and mean final D for both residual
variants. Each row uses 30 seeds.

| Group | Causes | Parallel items | Serial items | Parallel D | Serial D |
|---:|---:|---:|---:|---:|---:|
| 2 | 32 | 64.03 | 64.03 | 0.12598 | 0.12613 |
| 4 | 24 | 64.03 | 64.00 | 0.12174 | 0.12227 |
| 8 | 20 | 64.07 | 64.00 | 0.10752 | 0.10808 |
| 16 | 18 | 64.03 | 63.93 | 0.07262 | 0.07309 |

The [per-cause records](../runs/e2/confirmation/causes.csv) show
why the residual count hardly moves. Each variant covers all 900
convention groups across layouts and seeds. Of 1,920 sticking
drawers, parallel covers five and serial two. As the group grows
from two to sixteen, parallel keeps 48 to 62 extra copies of
convention items. The count follows the convention handles here.
A [longer history](#does-the-creation-test-look-back-far-enough)
recovers the missing sticking drawers with groups of four.
These runs cannot say how the count would scale if the test
found those drawers reliably.

In both modes at 64, local consistency keeps 64 items and admits
no sticking handles. Exhausted context and unpruned random creation
keep all 128 handles, including 32 on coins. Pruning keeps 32 by
design. Neither a full pool nor a fixed cap shows that the rule
has found the number of causes.

The [costs](../runs/e2/confirmation/resources.csv) include the
weights used to test candidates. Residual discovery starts with
7,264 such weights at 16 drawers and 115,072 at 64, before paying
for the items themselves. The table gives active and reserved
weights, updates, fits, processor time, speed and peak heap for
every arm and seed.

#### Does the creation test look back far enough?

At 64 drawers, **stretching the age alone found all 48 sticking
drawers across three seeds**. The frozen test found none. Age measures
the time since the last pull of the same handle.
A sticking drawer takes 64 steps on average to become ready again.

Use [paired development streams](../runs/e2-reach/table.csv) on
seeds 20031 to 20033 with groups of four. Keep parallel Q2 unchanged
apart from the history. In the longer history divide the elapsed
steps by the drawer count N instead of 16, still stopping at one.
Keep both old averages and add one for each handle and each
handle–outcome pair that retains 1 − 1/N per step. Since this found
more sticking drawers, try each change alone on the same streams.

Counts sum over seeds. An extra copy is a live item beyond the first
for the same cause. D is the mean squared error of the heads against
the filter over the last 10,000 pulls, averaged over seeds.

| History | Sticking found | Extra sticking copies | Convention D | Sticking D | Coin D | Overall D |
|---|---:|---:|---:|---:|---:|---:|
| Frozen | 0/48 | 0 | 0.20125 | 0.08234 | 0.00046 | 0.12133 |
| Both changes | 48/48 | 48 | 0.20242 | 0.08219 | 0.00046 | 0.12187 |
| Age alone | 48/48 | 48 | 0.20224 | 0.08222 | 0.00046 | 0.12179 |
| Slow average alone | 1/48 | 0 | 0.20126 | 0.08234 | 0.00046 | 0.12133 |

All four found all 24 convention groups with 168 extra copies and
picked no coins. Neither longer age arm missed a sticking handle.
Each kept 96 items for 24 causes per seed. None reached the target.

The slow average adds 384 weights per candidate. The test starts
with 164,224 weights instead of 115,072, with the same 128 warm-up
matches and 512 per window. Compare the 95 sticking handles still
under test in both the frozen and slow-average runs. The share of
error explained by history rose for every one. Final shares ranged
from 0.036 to 0.091 against 0.029 to 0.086 frozen. Fitting more
weights may have limited the gain. Even the best fell short of 0.1.

Age alone costs no extra weights. The short age explains the
coverage gap here, though stretching it also changes the scale of
short waits. With age alone the test admitted sticking handles
at shares of 0.101 to 0.151, from step 671,000 to 4,143,000.
It found the last drawer at steps 3,009,000, 3,023,000 and
3,380,000 in seed order. Coverage took most of the 4,194,304
steps. Sticking error barely changed, but the last item on
seed 20031 had only 51,304 steps left to learn.

Overall D rose on every seed with either longer age history.
The increase came mainly from conventions. Their mean D rose
from 0.20125 to 0.20224 with age alone and 0.20242 with both
changes. Later admissions may help explain it. Each new batch
of items clears the evidence windows of all remaining candidates.
On seed 20031 the last convention handle entered at step 2,615,000
frozen and 3,871,000 with age alone. This comparison leaves the
stage 1 verdict and its frozen settings in place.

### Why do supplied items miss?

This [development comparison](../runs/e2-supplied/) tests keeping at
16 and 64 drawers. It leaves creation and the stage 1 verdict alone.
Use groups of four, one item per cause and the same head and item
clocks as in stage 1. Compare the last 10,000 steps of each budget.
Report squared error for the items against their own handle's exact
probability and for the heads against all handles, by kind. Only
overall D has a target.

* **Pair** learns a separate offset and slope for each preceding
  action and outcome. Read the same stream at one, four and sixteen
  times the stage 1 budget. Longer runs only test the cost of learning.
* **Thin** runs four budgets. Train every head as before but keep
  a random quarter of item labels. Only these advance the item's
  label clock. Compare with Pair at the same step as well as with
  separate step choices.
* **Shared** pools all pulls outside each item's cause into one
  update with its own clock. Keep the pairs inside the cause separate.
  **Idle** supplies the exact update for outside pulls and learns
  the rest. **Touch** supplies the updates for pulls of the cause
  and learns the shared outside update. These three start at one
  half. **Exact** supplies both updates and the prior. **Start**
  begins with the exact prior and coefficients but trains separate
  pairs as in Pair. All five use the answer key at the ordinary
  budget. None is a proposed repair.

Use seeds 20031 to 20033 to choose among initial steps 0.003,
0.01, 0.03, 0.06, 0.1, 0.15, 0.2 and 0.3 for each size, arm and
budget. Use the stage 1 second-half sampling and bracket rule on
that arm alone. Without a bracket use the frozen step and flag the
choice. Also report Pair and Thin at the frozen step. Use that
step alone for Start. Exact has no item training. Report on seeds
20041 to 20045, paired across arms.

#### More labels help, but which update needs them?

The table gives mean final head error on the five
[paired seeds](../runs/e2-supplied/seeds.csv). Pair and Thin use
the frozen steps, 0.15 and 0.1 respectively at 16 and 64 drawers.
The other arms use the choices above. For Shared at 64 the three
largest steps failed on every choosing seed. Its 0.1 is the frozen
fallback. The [full table](../runs/e2-supplied/table.csv) includes
the separate step choices, counts, item errors, coins and ranges.

| Arm | 16 conventions | 16 sticking | 16 overall | 64 conventions | 64 sticking | 64 overall |
|---|---:|---:|---:|---:|---:|---:|
| Pair | 0.01235 | 0.06652 | 0.02291 | 0.20715 | 0.08210 | 0.12421 |
| Thin ×4 | 0.01320 | 0.06551 | 0.02301 | 0.20576 | 0.08162 | 0.12331 |
| Pair ×4 | 0.00529 | 0.04046 | 0.01279 | 0.19704 | 0.08140 | 0.11890 |
| Pair ×16 | 0.00172 | 0.01100 | 0.00362 | 0.02064 | 0.08014 | 0.03037 |
| Shared | 0.00123 | 0.00456 | 0.00187 | 0.00401 | 0.08250 | 0.02273 |
| Idle | 0.00068 | 0.00086 | 0.00067 | 0.00206 | 0.00338 | 0.00199 |
| Touch | 0.00051 | 0.00328 | 0.00119 | 0.00160 | 0.08176 | 0.02134 |
| Start | 0.01224 | 0.06128 | 0.02155 | 0.11605 | 0.07937 | 0.07798 |
| Exact | 0.00006 | 0.00030 | 0.00021 | 0.00131 | 0.00214 | 0.00131 |

At 64 drawers the heads learn 3,200 weights in every arm. The
items learn 12,288 in Pair, Thin and Start, 432 in Shared, 384
in Idle, 48 in Touch and none in Exact.

For comparison, always predicting each kind's long-run opening
rate gives [no-history D](../reference/workshop.py) of 0.2153
for conventions and 0.0820 for sticking drawers at 64. Pair is
close to both. Shared and Touch still do about as well as a
constant on sticking drawers.

**Conventions.** On the same four budgets, giving the items all
their labels instead of a quarter helped on every seed. At 16
drawers the gain in convention error ranged from 0.00526 to
0.01073. At 64 it ranged from 0.00812 to 0.00942. The heads saw
the same pulls in both cases. Yet about 512 labels per pair bought
0.01235 at 16 and only 0.19704 at 64. The label count alone
cannot explain the difference between sizes.

A convention group is pulled once in four steps on average at 16
and once in sixteen at 64. Between pulls the item must keep the
same bit through more updates. Pooling those updates gave each
one about 30,768 labels at 64, against 128 for separate pairs.
Convention error fell to 0.00401 with the same stream and step.
Pooling also tells the item which pulls it can treat alike and
changes how fast the step decays. This gain cannot all be assigned
to extra labels.

**Sticking drawers.** At 16, extra labels helped here too. At 64,
even with 16 budgets the heads still missed by 0.08014. Pooling
gave each recovery update about 32,209 labels and hardly helped.
What failed was the rise in opening probability between pulls.
With an exact reset on either handle, item error at 64 was zero
on the first step after a pull. It averaged 0.14622 on steps 2
through 16 and 0.10385 beyond step 64. Give the item the exact
rise instead and let it learn the reset. Its error over all gaps
fell from 0.07693 to 0.00102. Head error fell by 0.07655 to
0.08043 across the five seeds. The two arms used different selected
steps. The item itself already shows the failure before a head
tries to use it.

During training at 64, the previous item value varied little
when the recovery update got a label. Its variance within each
learned recovery map, averaged by label count, was 0.0049 in
Touch and 0.0588 in Start. Little variation makes a slope hard
to learn. It can also follow from a poor slope.

Each unrelated pull must close just 1/64 of the remaining distance
to one. Even starting all pairs at the exact solution and training
at the frozen step left sticking item error at 0.09538. Holding
the exact maps fixed reproduced the filter. So the item can
represent this rise but the tested updates do not reliably keep it.
These tests leave the cause of the miss open. They do not
diagnose the trace cell.

### Can an item learn the recovery?

**Yes for the heads, with a limit.** On [five new development
streams](../runs/e2-recovery/seeds.csv) at 64 drawers, sticking
head error fell to **0.02162** without the answer key. The item
gave the heads useful information about the climb. Its own estimate
still rose too slowly on many drawers. Overall error was **0.00680**,
above the target of about 0.0064.

Keep the ordinary budget, groups of four, one supplied host per
cause and the same heads. Keep Shared's separate updates for pulls
that touch the cause. Between them, fit one line to predict the
next host outcome from the previous item value. Train it only
when the host is pulled and the line made the prediction. Use
recursive least squares. This lets the variation in the previous
value set the size of the slope update.

First supply the set of actions that touch the cause. Then have
the item learn it. For the first 1/32 of the budget it predicts
one half while the heads keep training. At each host pull look
back 16 pulls. For each action take its last occurrence in that
window. How often does the host open after a success on that
action? After a failure? Compare each rate with the host's
overall opening rate. Require at least 24 examples of each outcome
and an average absolute difference above 0.20. A convention can
give opposite signs. A sticking drawer can give two drops.

Freeze those choices. Learn a separate line for each outcome of
each selected action and one line for the rest. Start learning
from the boundary without replay. No marks, neighbours, group
sizes or transition rates enter the test. Give a control the true
grouping after the same wait.

Use [seeds 20031 to 20033](../runs/e2-recovery/selection.json) to
choose the fit with the grouping given, then the wait and rate
threshold. Minimise mean overall D sampled every 100 pulls in the
second half. Exclude a setting if any run fails. Break ties in
[grid order](../runs/e2-recovery/settings.json), trying unbounded
predictions first. The chosen fit keeps all labels at equal weight.
For prediction only, limit the slope to ±0.9999, then move the
intercept just enough to keep the line in the unit interval on
inputs from zero to one. Keep the raw fit for the next update.

Before reporting on seeds 20051 to 20055, set the recovery test
halfway from 0.0820 to 0.00338. Require mean sticking head error
below 0.04269 without the key. For the move to 256 also require
mean final D and most seeds' final D below the exact threshold,
and sustained arrival on the doubling grid on most seeds.

[Mean error](../runs/e2-recovery/table.csv) over the last 10,000
pulls follows. The first three columns score heads. The last
scores the supplied items against their own hosts.

| Update | Conventions | Sticking | Overall | Sticking item |
|---|---:|---:|---:|---:|
| Pair | 0.20653 | 0.08162 | 0.12376 | 0.09224 |
| Shared | 0.00360 | 0.08201 | 0.02239 | 0.07878 |
| Idle, exact recovery | 0.00219 | 0.00320 | 0.00200 | 0.00078 |
| Least squares, grouping given | 0.00234 | 0.02073 | 0.00646 | 0.07221 |
| Same, after the wait | 0.00256 | 0.02162 | 0.00679 | 0.07068 |
| **Least squares, grouping learned** | **0.00259** | **0.02162** | **0.00680** | **0.07068** |

**What worked?** All five streams passed the recovery test,
with sticking error from 0.01989 to 0.02370. On average the heads
closed 77% of the gap from the constant to Idle on the same stream.
The test found all 160 relevant sticking actions across the five
streams, with no extras. For conventions it found all 320 and added
two. Giving the grouping after the same wait left sticking item
error unchanged.

**What remains?** From steps 2 through 16 after a sticking pull,
item error fell from Shared's 0.14958 to 0.00724. Beyond 64 steps
it rose from 0.10914 to 0.12712. The heads can rescale an informative
item. Its value alone is still a poor probability estimate. For
example, the median fitted sticking slope across the 80 items was
0.99176. At that slope the bounded line can close at most 0.00824
of the remaining distance to one per step. The true fraction is 1/64.

Change just the training of the shared line with the grouping
given from the start. Keep predicting from the item's own value.
An exact target replaces a binary label with the filter probability.
An exact input replaces the previous value in the fit, including
in the prediction used to compute its error.

| Update and substitution | Conventions | Sticking | Overall |
|---|---:|---:|---:|
| Shared, constant step 0.01 | 0.00921 | 0.08096 | 0.02493 |
| Shared, exact target | 0.00132 | 0.08084 | 0.02096 |
| Least squares, exact target | 0.00102 | 0.06454 | 0.01674 |
| Least squares, exact input | 0.00271 | 0.01066 | 0.00413 |

Shared with exact inputs diverged on every stream. Neither holding
the step constant nor removing label noise rescued Shared. Exact
targets made least squares worse. Exact inputs helped it and
brought sticking item error down to 0.01620. That points to learning
from the item's own imperfect values as a remaining obstacle.
The input control uses the answer key. [Later runs](#can-an-item-learn-the-late-climb)
found that the limit on the line was the obstacle instead.

**At 256**, keep the unchanged comparison deferred. Only one
learned run finished below the pinned target and two arrived on
the doubling grid. These are related checks on late performance.
Even with the grouping given from the start, mean D missed.

There is a second reason to wait. The first 1/32 of the budget
gives 1,024 host labels in expectation at either size. A given
action occurs in a full 16-pull window with probability
1 − (1 − 1/(2N))^16. That gives about 121 examples per action
at 64 drawers and 32 at 256. With an even split that is about
60 and 16 per outcome. The rule needs 24 of **each** outcome.
These are estimates from the sampling rule. We have no run at
256. Revisit the prefix, the hand-set window or the support floor
before taking this rule there. The stage 1 verdict stands.
Dropping items still requires the last size.

### Can an item learn the late climb?

**Yes at 64 drawers.** On [ten fresh development
streams](../runs/e2-climb/seeds.csv) overall error fell to
**0.00262**, against a target of about 0.0064. Every stream finished
below the target, and below it at every check from 2,048,000 pulls.
This rule uses no answer key. What stood in the way was the limit that
the [rule above](#can-an-item-learn-the-recovery) put on the fitted
line, not learning from the item's own predictions.

An item's value is its answer for its own handle. Between pulls a
fitted line, an offset plus a slope times the old value, gives the new
one. The true climb at 64 drawers has offset 1/64 and slope 63/64.
With no limit, a slope above one early in training lets the value run
away. The earlier limit stopped that by cutting the slope and then the
offset. At a slope of 0.99 it leaves an offset of at most 0.01,
however large the fitted one is. The climb then stays too slow.

**Protocol.** Keep the earlier rule's least squares, grouping test,
heads and budget. Change only how the item is limited. On seeds 20031
to 20033, with the grouping given,
[choose](../runs/e2-climb/selection.json) the lowest overall error
sampled in the second half, as before. Try each limit without
forgetting and with old labels fading (`c` = 200). Commit the choice.
Then report on seeds 20061 to 20070 with the grouping learned. Ask for
the three conditions set there: mean final D below the exact
threshold, most seeds below it, and a sustained arrival on most seeds.

An item **finds the climb** if its line, started at 1/N and followed
without any bound on the value, stays within 0.1 of the truth for 4N
steps. These are the [choosing runs](../runs/e2-climb/choose.csv)
without forgetting, with 48 sticking items in all.

| Limit | Find the climb | Sticking item error | Overall D |
|---|---:|---:|---:|
| None | 29 | 0.03111 | 0.02663 |
| Earlier rule: cut the slope, then the offset, for prediction only | 13 | 0.05442 | 0.00625 |
| The same cut, kept by the fit | 0 | 0.08900 | 0.00564 |
| Cut the slope only, keep it, and bound the value | 47 | 0.00742 | 0.00303 |
| **Bound the value from 0 to 1, leave the line alone** | 48 | 0.00065 | 0.00226 |
| Predict with the best line that stays from 0 to 1 | 48 | 0.00081 | 0.00235 |
| The same line, kept by the fit | 48 | 0.00086 | 0.00232 |

Every unlimited item left the unit interval at some point, one of them
reaching 5 × 10¹⁴. Bounding the value stops the runaway and leaves the
offset alone. Choosing the best line in the interval does as well
without being kept, so keeping it is not what matters. The bound on
the value also covers the predictions made just after a pull of the
cause, which the earlier rule left alone. The best line does not touch
those, so limiting the line between pulls is enough by itself. When
the fit keeps the earlier cut line, no item finds the climb. Fading
old labels did not beat the chosen setting under any limit.

[Mean error](../runs/e2-climb/table.csv) over the last 10,000 pulls of
the ten reporting streams follows. These columns score the heads. The
last counts the seeds below the target and the sustained arrivals.
Only the second and third rows use no answer key.

| Update | Conventions | Sticking | Overall | Below, arrived |
|---|---:|---:|---:|---:|
| Exact climb, supplied by the answer key | 0.00213 | 0.00312 | 0.00196 | 10, — |
| Earlier rule, grouping learned | 0.00259 | 0.02207 | 0.00692 | 3, 5 |
| **Bounded value, grouping learned** | 0.00231 | 0.00542 | 0.00262 | 10, 10 |
| Same, grouping given after the wait | 0.00229 | 0.00542 | 0.00261 | 10, 10 |
| Same, grouping given from the start | 0.00213 | 0.00436 | 0.00227 | 10, 10 |
| Same, also given the exact previous value | 0.00243 | 0.00867 | 0.00350 | 10, 10 |

The next table scores the sticking items themselves by steps since the
drawer was last pulled. The last column counts items with error below
0.005. Under the new rule 156 of the 160 items find the climb, against
40 before. That test follows the bare line. With the value kept from 0
to 1 at each step, as the rule keeps it, all 160 do. A supplied climb
has no learned line to count.

| Update | 1 | 2 to 16 | 17 to 64 | Over 64 | Accurate items |
|---|---:|---:|---:|---:|---:|
| Exact climb, supplied by the answer key | 0.00211 | 0.00167 | 0.00073 | 0.00010 | — |
| Earlier rule, grouping learned | 0.00134 | 0.00835 | 0.04877 | 0.11268 | 42 of 160 |
| **Bounded value, grouping learned** | 0.00108 | 0.00081 | 0.00052 | 0.00041 | 160 of 160 |
| Same, given grouping and exact previous value | 0.00108 | 0.00178 | 0.00733 | 0.01499 | 72 of 160 |

**Its own predictions beat the exact ones.** Giving the fit the exact
previous value helped the earlier rule. It hurts this one. Late error
rises from 0.00040 to 0.01499 with the grouping given in both. A
likely reason is that the fit then no longer sees the effect of its
own line. A small error in the slope goes uncorrected and adds up over
many steps. We did not test that reason alone.

**Running away.** Without a limit one of the ten runs failed outright,
so that arm has no mean. Under the chosen rule no value can pass one,
and the largest variance of an item's fit inputs over all sticking
items was 0.080.

**What is left** is small. Learning the grouping costs 0.00035 of
overall error, nearly all of it from the wait. Next to the exact climb
the rule loses 0.00066.

**At 16 drawers** the same runs on seeds 20071 to 20080 split the rule
in two. With the grouping given, all 40 items find the climb and all
ten seeds arrive, at an overall error of 0.00073. With the grouping
learned, no seed reaches the target of about 0.0063 and the error is
0.01733. The climb is not at fault. The grouping test missed 67 of the
80 handles that empty a sticking drawer. It asks for a change of more
than 0.20 in the opening rate within 16 pulls. By arithmetic a pull
of such a handle changes that rate by 0.388 at 64 drawers and by 0.188
at 16, where a drawer refills sooner.

**What this means for the larger comparison.** The advice was to wait
at 256 drawers because an item could not yet learn the recovery at 64.
That reason is gone. Its other reason stands. The window, the
threshold and the number of examples fit 64 drawers. They fail at 16,
and at 256 the wait gives too few examples. A run at 256 needs a
grouping test that adapts to the size. The climb there is also four
times slower and is untested. [Later runs](#can-one-test-find-the-pulls-that-matter-at-every-size)
found such a test. At 64 the stage 1 verdict came from the
old item update. Judging keeping again would take fresh confirmation
seeds with this one. These are development streams, so that verdict
stands.

For a study of whether creation tests ask twice for the same item, an
item that climbs too slowly is a second cause of repeated requests. It
leaves an error that a new item could still explain. This update would
remove that cause. [Later runs](#do-items-the-learner-finds-reach-the-target)
use it with creation.

### Can one test find the pulls that matter at every size?

**Yes at 16 and at 64 drawers.** One rule, with nothing set per size
and no answer key, meets all three conditions on [ten fresh development
streams](../runs/e2-grouping/seeds.csv) at each size. Overall error is
**0.00075** at 16 and **0.00254** at 64, against targets of about 0.0063
and 0.0064. All twenty streams finish below their target and arrive.
At 16 the [rule above](#can-an-item-learn-the-late-climb) left the error
at 0.01539 on the same streams, and none arrived.

A pull **matters** to an item if it touches the item's own cause. The
grouping test watches for the first 1/32 of the budget. It then gives
each pull that seems to matter its own lines in the item's fit. The
earlier test looks back 16 pulls. It wants 24 examples of each outcome
and a change of more than 0.20 in the item's opening rate.

**The new rule** changes both parts.

- **Look back in proportion to the number of actions A.** The window is
  A/8 pulls: 4, 16 and 64 at 16, 64 and 256 drawers. Each item gets
  about 1,024 labels during the wait at any size. With this window each
  pull has a recent example in about 12% of them, also at any size.
- **Ask how sure the change is, not how large.** Split the item's labels
  by the action's last outcome in the window: a success, a failure, or
  no pull there. The evidence is the log-likelihood gained by giving the
  three groups their own opening rates in place of one, in nats. It must
  pass log(A/0.001). For a pull that does not matter and independent
  labels, about 0.001 wrong pulls per item would pass.

A learner knows how many actions it has. The first part still assumes
that causes last for a number of pulls in proportion to that number.
This world is built that way. After each step an empty drawer refills
with probability 1/N, and the bit of a convention of four drawers flips
with probability 0.16/N. Both are proportional to 1/N. A world where they
are not would need another way to set the window.

**Protocol.** Keep the update, heads, wait and budget of the late climb.
On seeds 20031 to 20033 at both sizes, cross the old test and three
levels of evidence with five windows. Count wrong pulls, missed or
added, over the pulls that matter. Take the lowest sum over the two
sizes at the full wait. Break ties by the same count at half the wait.
We had seen a first count on these seeds before writing this criterion.
Four settings made no error at the full wait. At half the wait the
[chosen one](../runs/e2-grouping/selection.json) missed 2 of 360 pulls.
The old test with the same window missed 94 and added 20. With A/4 it
missed only one, at 16 drawers, where one pull weighs as much as four
at 64. The margin between those two settings is small.
Commit the choice, then report on seeds 20081 to 20090 at 64 drawers and
20091 to 20100 at 16.

Each arm below has the same update. "Old" and "new" name the two parts of
the rule. [Errors](../runs/e2-grouping/table.csv) are means over the last
10,000 pulls. The two columns of wrong pulls are totals over ten streams,
as missed + added. The pulls that matter number 160 and 80 at 16 drawers,
and 640 and 320 at 64.

| Drawers | Window, test | Wrong, conventions | Wrong, sticking | Sticking error | Overall error | Below, arrived |
|---|---|---:|---:|---:|---:|---:|
| 16 | Old, old | 0 + 0 | 60 + 0 | 0.05996 | 0.01539 | 1, 0 |
| 16 | New, old | 0 + 0 | 0 + 0 | 0.00135 | 0.00074 | 10, 10 |
| 16 | Old, new | 0 + 2 | 0 + 0 | 0.00135 | 0.00075 | 10, 10 |
| 16 | **New, new** | 0 + 1 | 0 + 1 | 0.00136 | 0.00075 | 10, 10 |
| 16 | Grouping given after the wait | — | — | 0.00135 | 0.00074 | 10, 10 |
| 64 | Any of the four | 0 + 0 | 0 + 0 | 0.00521 | 0.00254 | 10, 10 |
| 64 | Grouping given after the wait | — | — | 0.00521 | 0.00254 | 10, 10 |

**What the test costs** is now next to nothing. At 64 it selected exactly
the pulls that matter, so its runs equal those with the grouping given.
At 16 two pulls that do not matter got lines of their own, on two
streams. That raised overall error by 0.00005 and 0.00003 there. One of
the two arrived at 256,000 pulls instead of 128,000.

**What stood in the way at 16** was the old window together with the
fixed size of change. All 60 missed pulls had enough examples. Sixteen
pulls is as long as a drawer there takes to refill on average, so the
opening rate had mostly recovered within the window. Either change alone
repairs this. The shorter window makes the change larger. Weighing the
evidence accepts a smaller change that is well supported.

**A count at 256 drawers** trains nothing and decides nothing about the
learner. On [five streams](../runs/e2-grouping/counts.csv) there are 1,280
convention pulls and 640 sticking pulls that matter.

| Window, test | Missed, conventions | Missed, sticking | Added |
|---|---:|---:|---:|
| Old, old | 1,278 | 640 | 3 |
| New, old | 0 | 0 | 11 |
| Old, new | 34 | 72 | 2 |
| **New, new** | 0 | 0 | 3 |

This confirms what was only arithmetic before. With the old window every
miss of the old test at 256 had too few examples. Only the window in
proportion to A finds every pull at all three sizes. With it the old test
does as well at 16 and 64 as the chosen one. The new test earns its place
when there are fewer labels, and by adding fewer pulls at 256.

**The level 0.001 is nominal.** The rule added five pulls over the 780
items of the three sizes, where 0.8 would be expected. An item's
successive labels are related, because a convention often still holds at
the next pull. So chance produces more evidence than the formula allows.

**What this means next.**

- **The growth study** can use this rule for a new item, and
  [now does](#do-items-the-learner-finds-reach-the-target). It has been
  tested with one look after about 1,024 labels, and only with groups of
  four. Looking again and again as evidence grows would add more pulls by
  chance and needs its own allowance.
- **A fresh confirmation series** at 16 and 64 drawers no longer waits
  for a grouping test. These are development streams, so the stage 1
  verdicts stand until such a series runs.
- **At 256** the test can be tried. An item [does learn the climb
  there](#does-the-learner-reach-the-target-at-256-drawers), four times
  slower than at 64.

### Do items the learner finds reach the target?

**Yes at 16 drawers, no at 64.** With nothing supplied, the learner
creates its own items and learns to predict with them. On [ten fresh
development streams](../runs/e2-found/seeds.csv) at each size, overall
error is **0.00060** at 16 and **0.00794** at 64, against targets of about
0.0063 and 0.0064. All ten streams arrive at 16 and none at 64.

The miss at 64 is not in the items. The learner found every cause, chose
the right pulls for it and learned an accurate item. The heads had not yet
learned to read the late ones. A head's step shrinks with every pull of
its handle, so an item that comes late is taken up slowly. Starting the
heads' steps again whenever items arrive brings all ten streams at 64 to
the target, at an error of **0.00121**.

**An item's life.** The creation test admits it. It answers one half while
it watches its next 1,024 labels, the wait of the
[grouping test](#can-one-test-find-the-pulls-that-matter-at-every-size).
Then it looks once at which pulls matter, and from the next label on it
learns with the [bounded value](#can-an-item-learn-the-late-climb).
Supplied items live the same way from the start of the stream.

**Protocol.** Use the residual test in parallel mode, with
[age counted up to N steps](#does-the-creation-test-look-back-far-enough)
and at most 2N items. Leave the test itself as it was. Nothing is tuned.
Seeds 20031 to 20033 were a pilot. The arm that restarts the heads was
added after the first pilot stream at 64 drawers. Then all arms ran on
seeds 20141 to 20150 at 64 drawers and 20151 to 20160 at 16. Each size
asks for the three conditions used above: mean final D below the exact
threshold, most seeds below it, and a sustained arrival on most seeds.

[Errors](../runs/e2-found/table.csv) are means over the last 10,000 pulls
and score the heads. The last two columns count the seeds below the target
and the sustained arrivals, and give the first check from which every
arriving seed stays below it. All ten seeds of an arm agree on that check.

| Drawers | Items, update | Conventions | Sticking | Overall | Below, arrived | From |
|---|---|---:|---:|---:|---:|---:|
| 16 | Supplied, old | 0.01368 | 0.06603 | 0.02345 | 0, 0 | — |
| 16 | Found, old | 0.00490 | 0.06471 | 0.01873 | 0, 0 | — |
| 16 | Supplied, new | 0.00068 | 0.00123 | 0.00075 | 10, 10 | 128,000 |
| 16 | **Found, new** | 0.00035 | 0.00133 | 0.00060 | 10, 10 | 256,000 |
| 16 | Same, heads restarted | 0.00042 | 0.00099 | 0.00057 | 10, 10 | 256,000 |
| 64 | Supplied, old | 0.20689 | 0.08147 | 0.12392 | 0, 0 | — |
| 64 | Found, old | 0.20276 | 0.08187 | 0.12195 | 0, 0 | — |
| 64 | Supplied, new | 0.00225 | 0.00541 | 0.00259 | 10, 10 | 2,048,000 |
| 64 | **Found, new** | 0.00060 | 0.03016 | 0.00794 | 0, 0 | — |
| 64 | Same, heads restarted | 0.00070 | 0.00223 | 0.00121 | 10, 10 | 4,096,000 |

**When items came.** The table takes the first item of each cause in the
new found arm. Labels left are its host's pulls after the look, which are
all it can learn from. An item supplied at the start has at least 31,230.

| Drawers | Kind | Causes found | Admitted: first, median, last | Fewest labels left |
|---|---|---:|---|---:|
| 16 | Convention | 20 of 20 | 19,000, 20,000, 35,000 | 30,420 |
| 16 | Sticking | 40 of 40 | 19,000, 51,000, 112,000 | 28,450 |
| 64 | Convention | 80 of 80 | 74,000, 254,500, 1,035,000 | 23,419 |
| 64 | Sticking | 160 of 160 | 314,000, 1,339,500, 2,443,000 | 12,761 |

Watching took 118,675 to 145,652 pulls at 64 drawers. [Each
item](../runs/e2-found/items.csv) has its admission, its look and its
labels on record.

**What does not stand in the way at 64.**

- *A cause never found.* None. The frozen history, which counts age to
  16 steps, finds none of the 160 sticking drawers even with the new
  update. Its overall error is 0.02085.
- *Watching too long.* Every item finished watching, and even the latest
  copy had 8,781 labels left.
- *A wrong grouping.* The 555 items missed no pull that matters and added
  one that does not.
- *Too few labels for the item.* No item's error exceeds 0.0044. The mean
  over sticking items is 0.00092.
- *A full limit.* It never filled and nothing was refused.

**What does: late items meet slow heads.** On the sticking drawers the
items are off by 0.00092 and the heads that read them by 0.03016. After n
pulls of its handle a head's step has shrunk by a factor of 1 + n/1,000.
At the median admission of a sticking drawer that is already more than 11.
Head error grows with the time of admission, from 0.016 for drawers found
before step 500,000 to 0.045 for those found after 2,000,000.

Two controls replay the hosts of the found arm on the same streams with no
creation test. They use hindsight and are not learners to propose. Both
compare with the found arm at 64 drawers.

| Hosts replayed | Admitted | Overall error | Arrived |
|---|---|---:|---:|
| All of them, as found | As found | 0.00794 | 0 |
| All of them | From the start | 0.00211 | 10 |
| The first of each cause | As found | 0.00646 | 4 |

The first two rows have the same items and differ only in when these
start. So timing alone accounts for the miss. The first and last rows
differ only in the later copies, which add to the error a little. A likely
reason is that a head divides its step by the squared length of its input.

The supplied arm is no matched partner for the last row. It takes the
first handle of each cause, and for 139 of the 240 causes the creation
test found another handle first.

**Restarting the heads** needs no answer key. It changes nothing about the
items, since the creation test never sees the heads. All ten streams at 64
stay below the target from 2,896,309 pulls at the latest on the finer
grid. The restart is crude. It resets every head at every admission. The
[next study](#how-should-the-heads-learn-when-an-item-comes-late) compares
it with gentler rules.

**Fewer copies.** The new update also leaves less for the creation test to
find. At 64 drawers the test keeps 24 convention items per stream instead
of 63, for eight groups. It still makes an item for nearly every sticking
handle, 315 of 320. The last sticking drawer is found at step 2,443,000 at
the latest, against 3,673,000 with the old update.

**What this means next.**

- **For the test's own clock.** Before deciding on an item, the creation
  test fits a prediction of its own for each handle. That fit is carried
  over when an item arrives, and its step has shrunk like that of a
  head. The heads show that this can matter a great deal at 64 drawers.
  It does: [starting that step again](#should-a-waiting-candidates-step-start-again)
  makes fewer copies there and finds the last cause sooner.
- **For a fresh confirmation series.** Supplied items are ready at both
  sizes, found items at 16. At 64 with the present head steps, such a
  series would most likely record that finding fails, because of the
  heads. The next study settles the heads' steps. Restarted
  heads arrive at twice the supplied items' time on the doubling grid at
  both sizes, which is the most that the stage 1 rule allows.
- **The stage 1 verdicts stand.** These are development streams.

### How should the heads learn when an item comes late?

**Start every head's step again whenever items arrive.** This full restart
was a [control above](#do-items-the-learner-finds-reach-the-target). It is
now the rule. On [ten fresh development streams](../runs/e2-heads/seeds.csv)
at each size, found items reach the target on all ten, with an overall
error of **0.00058** at 16 drawers and **0.00133** at 64. Supplied items do
not change at all. We tried three gentler rules and none was clearly
better.

**The step.** After n pulls of its handle a head learns with a step of
0.1/(1 + n/1,000), divided by the larger of one and its squared input
length. That stays. The rules differ only in when n starts again from
zero. None uses the answer key or a number set for one size.

| Rule | What starts again | When |
|---|---|---|
| Today | Nothing | — |
| **Restart** | Every head | Items are admitted |
| Look | Every head | An item finishes watching |
| Touched | The heads of the item's own handle and of the pulls it found to matter | An item finishes watching |
| Weights | In every head, the bias and the weight that reads the item | An item finishes watching |

There were two reasons to look for something gentler. A new item answers
one half for its first 1,024 labels, so at its admission there is nothing
to read yet. And a restart makes every head noisy, also those that need no
new item. The last two rules restart only what might need it. Touched uses
the grouping that the item learned itself, not the layout. It assumes that
an item helps to predict the pulls that move it. That holds in this world
and need not hold in another.

**Choosing.** All five rules ran on seeds 20031 to 20033 at both sizes. The
[settings](../runs/e2-heads/settings.json) fixed the test before any run.
The full restart stays unless a gentler rule cuts the error over the second
half of the stream by at least a tenth, both sizes taken together. It must
also not make that error or the final one more than a tenth worse at either
size, and not arrive later. [No rule did](../runs/e2-heads/selection.json).

| Rule | Second half, against restart: 16, 64 | Final error, against restart: 16, 64 |
|---|---:|---:|
| Look | 1.00, 1.05 | 1.01, 1.00 |
| Touched | 0.95, 1.01 | 0.98, 1.27 |
| Weights | 0.96, 1.30 | 0.94, 1.97 |

**Reporting.** Today's step, the restart and the nearest rival, touched,
then ran on seeds 20161 to 20170 at 64 drawers and 20171 to 20180 at 16.
[Errors](../runs/e2-heads/table.csv) are means over the last 10,000 pulls.
From is the median first check from which a stream stays below the target.

| Drawers | Items, rule | Conventions | Sticking | Coins | Overall | Below, arrived | From |
|---|---|---:|---:|---:|---:|---:|---:|
| 16 | Found, today | 0.00036 | 0.00152 | 0.00037 | 0.00065 | 10, 10 | 256,000 |
| 16 | **Found, restart** | 0.00040 | 0.00107 | 0.00043 | 0.00058 | 10, 10 | 256,000 |
| 16 | Found, touched | 0.00040 | 0.00106 | 0.00037 | 0.00056 | 10, 10 | 256,000 |
| 16 | Supplied, today or restart | 0.00075 | 0.00135 | 0.00038 | 0.00081 | 10, 10 | 128,000 |
| 16 | Supplied, touched | 0.00074 | 0.00131 | 0.00038 | 0.00079 | 10, 10 | 128,000 |
| 64 | Found, today | 0.00060 | 0.03000 | 0.00042 | 0.00790 | 0, 0 | — |
| 64 | **Found, restart** | 0.00074 | 0.00225 | 0.00160 | 0.00133 | 10, 10 | 4,096,000 |
| 64 | Found, touched | 0.00063 | 0.00454 | 0.00042 | 0.00155 | 10, 10 | 4,096,000 |
| 64 | Supplied, today or restart | 0.00224 | 0.00532 | 0.00048 | 0.00257 | 10, 10 | 2,048,000 |
| 64 | Supplied, touched | 0.00211 | 0.00438 | 0.00048 | 0.00227 | 10, 10 | 2,048,000 |

So the restart [passes at both sizes](../runs/e2-heads/verdict.json).
Today's step passes at 16 only. Supplied items are there from the start,
before any head has learned, so the restart has nothing to start again.
The rules do not touch the items. All found arms of a stream admitted the
same items at the same steps, with the same errors, and the runner refuses
a difference.

**What the restart costs.** Coins need no item, so their error shows the
noise alone. [Right after an admission](../runs/e2-heads/after.csv), over
10,000 pulls, it averages 0.0120 at 64 drawers against 0.0019 with today's
step, and 0.0115 against 0.0045 at 16. It stays near 0.01 as long as items
keep coming and falls once they stop. At the end it is still 0.0016 at 64.
Touched adds none of this noise.

**Why the noise is worth it.** At 64 drawers touched ends with twice the
error on sticking drawers. It raises a head's step once for each item that
the head needs. The restart raises it again at every later admission too,
and a head that has not finished reading an item uses that. Touched does
quiet the heads. Over the second half of the stream the two effects cancel,
and the error is the same within a hundredth of its size.

**When found items arrive.** On the doubling grid they take exactly twice
as long as supplied ones, on all ten streams at both sizes. That is the
most the [stage 1 rule](#stage-1--frozen-comparison-at-16-and-64-drawers)
allows. At 64 drawers it is also the last check. At the one before, after
2,048,000 pulls, seven of the ten streams had a cause whose first item was
still missing or watching. On the [finer grid](../runs/e2-heads/ratios.csv)
the restart stays within twice the supplied time on ten streams at 16 and
on eight at 64.

An item that comes after a stream has arrived can lift its error again.
This happened on one of the ten streams at 64 drawers, to 0.0068 against a
target of 0.0064 at worst. It fell between two checks.

**What this means next.**

- **For the test's own clock.** Use `heads=restart` in both arms. The
  creation test never sees the heads, but the heads see its admissions. They
  restart once at each step with an admission, however many items come at
  that step. So the number of copies does not say how often they restart. If
  a clock changes the number or the timing of those steps, it also changes
  the heads' noise. Report both beside the copies, the error on coins and the
  arrival times. The [comparison](#should-a-waiting-candidates-step-start-again)
  does so.
- **For a fresh confirmation series.** Nothing about the heads stands in
  the way now. Give every source that admits items the restart. Supplied
  items keep today's results to the last digit. The trained cells admit no
  item, so their heads keep today's step as well. Expect found items to sit
  exactly at the limit of twice the supplied time.
- **For 256 drawers.** The restart relies on admissions that come to an end
  or grow rare. While items keep coming, the coins alone add about 0.003 to
  the overall error, nearly half the target. If admissions never slow down
  there, touched is the rule to try first. No run here says whether they
  will.
- **The stage 1 verdicts stand.** These are development streams.

### Should a waiting candidate's step start again?

**Yes. Start the step of the creation test's own fits again whenever items
arrive.** On [ten fresh development streams](../runs/e2-clock/seeds.csv) at 64
drawers this makes 19 copies a stream instead of 32, and the last cause gets
its first item 486,000 pulls sooner. At 16 drawers it makes next to no
difference. No cause is missed and no coin gets an item under either rule.

**The two clocks.** Before the learner makes an item for a handle, that
handle is a *candidate*. It fits one prediction of its outcome from the items
there are, and a second one of what the first still misses. The test asks how
much the second explains. When another item arrives first, the waiting
candidate keeps both fits and collects its evidence anew. The rules differ
only in the step, 0.1/(1 + n/1,000) divided by the larger of one and the
squared input length.

| Rule | What n counts |
|---|---|
| Keep, as before | The candidate's labels since the start |
| **Restart** | Its labels since the last step at which items arrived |

**Protocol.** Everything else is equal. Items learn and heads restart as in
the [study above](#how-should-the-heads-learn-when-an-item-comes-late), and
the test asks for the same share over the same window. The
[test of "clearly better"](../runs/e2-clock/settings.json) was fixed before
any stream that counts. Keep stays unless restart holds every line and gains
something. At neither size may it miss more causes, make more items for
coins, lose an arrival or arrive later on the doubling grid. The final error
is judged by its ratio to that of keep. The geometric mean of the two sizes'
ratios may not exceed 1, and neither ratio may exceed 1.1. To gain, restart
must cut the arrival time on the finer grid or the number of copies by a
tenth, again as the geometric mean of the two sizes, and on more streams than
not.

Seeds 20031 to 20033 were for choosing. They exposed a mistake in the last
line, which had asked for more streams better than worse at each size and so
ruled out any gain at one size alone. It was corrected before the reporting
runs. On the reporting streams both versions give the same answer. Those are
seeds 20181 to 20190 at 64 drawers and 20191 to 20200 at 16.

**Result.** [Restart passes every line](../runs/e2-clock/verdict.json). Its
final error is 2% higher than that of keep at 16 drawers and 28% lower at 64,
a geometric mean of 0.86. The
[figures](../runs/e2-clock/differences.csv) are means over ten streams. The
last column counts the streams where restart gives a lower, an equal and a
higher figure.

| Drawers | Per stream | Keep | Restart | Lower, equal, higher |
|---|---|---:|---:|---:|
| 64 | Last cause gets its first item | 2,097,500 | 1,611,300 | 10, 0, 0 |
| 64 | Every cause has an item that has looked | 2,230,323 | 1,742,785 | 10, 0, 0 |
| 64 | Steps at which items arrive | 40.7 | 30.4 | 10, 0, 0 |
| 64 | Last of those steps | 2,956,600 | 1,875,300 | 10, 0, 0 |
| 64 | Copies | 31.7 | 19.1 | 10, 0, 0 |
| 64 | Candidates' labels | 2,892,939 | 3,089,235 | 0, 0, 10 |
| 64 | Labels left to the first item of a cause, fewest | 15,355 | 19,185 | 0, 0, 10 |
| 64 | Arrival, finer grid | 2,850,228 | 2,280,498 | 10, 0, 0 |
| 16 | Last cause gets its first item | 74,200 | 74,200 | 0, 10, 0 |
| 16 | Steps at which items arrive | 6.3 | 5.9 | 3, 7, 0 |
| 16 | Copies | 16.0 | 15.3 | 6, 4, 0 |
| 16 | Arrival, finer grid | 175,717 | 176,262 | 1, 8, 1 |

All streams of both rules [reach the target](../runs/e2-clock/table.csv).

| Drawers | Items, rule | Conventions | Sticking | Coins | Overall |
|---|---|---:|---:|---:|---:|
| 16 | Found, keep | 0.00034 | 0.00110 | 0.00043 | 0.00055 |
| 16 | **Found, restart** | 0.00034 | 0.00115 | 0.00042 | 0.00056 |
| 16 | Supplied | 0.00071 | 0.00138 | 0.00039 | 0.00080 |
| 64 | Found, keep | 0.00085 | 0.00264 | 0.00217 | 0.00163 |
| 64 | **Found, restart** | 0.00069 | 0.00250 | 0.00084 | 0.00118 |
| 64 | Supplied | 0.00222 | 0.00526 | 0.00046 | 0.00254 |

The gain in error at 64 is less certain than the gain in copies. One stream
of keep, 20182, made a last copy 85,000 pulls before the end. That restarted
every head, and the stream ended at 0.00469. Without that stream the means
are 0.00129 and 0.00117. On sticking drawers restart ends slightly higher on
eight of the ten streams.

**Why only at 64.** With keep, the median item at 64 drawers is made after
8,969 labels, when its candidate's step has shrunk about tenfold. At 16 it is
1,609 labels and a factor of 2.6. A likely reason for the copies is that such
a candidate cannot take up the new item before its next window fills. It
would then still find an error that history explains and ask for an item that
is already there. Each step at which items arrive then empties every window, and
filling one again takes about 61,000 pulls. Ten steps fewer are therefore
about 600,000 pulls, close to what the last cause gains.

Both clocks give the same first admission, with the same shares. After it the
shares of the waiting candidates can differ. Heads and items cannot see that,
so every scored block agrees to the last digit until the clocks first admit
different items. At 64 drawers
most conventions have an item by then, so it is mostly the sticking drawers
that are found sooner.

**When found items arrive.** On the doubling grid the median stays at twice
the supplied items' time at both sizes. At 64 drawers four of the ten streams
now arrive one check earlier, together with the supplied items, and no stream
of keep does. By the check at 2,048,000 pulls every cause has an item that
has looked on all ten streams, against three with keep. On the
[finer grid](../runs/e2-clock/ratios.csv) the ratio of medians falls from 2.00
to 1.68, so there is some slack there. The stage 1 rule uses the median on
the doubling grid, and that is still exactly at its limit.

**What this means next.**

- **For a fresh confirmation series.** Give the source that finds its own
  items `heads=restart` and `fits=restart` in `bin/e2.ml`. Supplied items and
  trained cells have no creation test, so nothing changes for them. No choice
  about the learner is left open.
- **For 256 drawers.** Candidates wait longer there and their step shrinks
  further, so the difference may grow. No run here says so.
- **The stage 1 verdicts stand.** These are development streams.

### Do the verdicts change on fresh streams?

**Yes. Finding is judged now, and it depends on how many items the learner may
keep.** With room for copies it finds the state it needs at both sizes. With
at most N/2 items, as many as the cells have channels, it does not at either.
Keeping holds at 64 drawers, where neither cell reaches the target. At 16 it
fails again, now on a tie. A [later try](#do-the-trained-cells-gain-from-centred-heads-too)
with another step for the heads did not bring the cells there either.

The [first series](#stage-1-results) could not judge finding, because even
the handed items missed the target. Four of the studies above then changed how
an item learns, how it finds the pulls that matter, and what starts learning
afresh when an item arrives. All of that was done on development streams.
This series puts the learner they left to the same rule on fresh ones.

**Protocol.** Everything here was fixed before the first of these streams
ran. Use seeds **20201 to 20230** for every arm at both sizes, with groups
of four and 65,536 × N pulls. The [settings](../runs/e2-fresh/settings.json)
hold each arm's command.

| Arm | State | Limit or width |
|---|---|---|
| Handed items | One item for each hidden cause, from the start | N/8 + N/4 items |
| Found items, narrow | Items the learner makes, as [chosen last](#should-a-waiting-candidates-step-start-again) | At most N/2 |
| Found items, wide | The same | At most 2N, one for each handle |
| Trace cell, GRU | Trained memory, with the [steps chosen before](#steps-chosen-on-the-workshop) | N/2 channels |
| Exact beliefs | The filter's own, one for each cause | |

**Two limits.** The first series let the learner keep N/2 items, as many as
the cells have channels. Every development stream since then allowed 2N,
because the learner makes several items for one cause, which we call copies.
So the maintainer [chose](https://github.com/lukstafi/deep-schema/issues/92#issuecomment-8188337722)
to judge finding twice, and each verdict is named with its limit.

- **Finding with at most N/2 items** is the first series' question. Only
  this one compares sources of equal width.
- **Finding with at most 2N items** asks whether the learner can find what
  it needs when copies cannot use up the room.

Neither verdict replaces the other. If they differ, the limit is what
separates them.

**The rule** is that of [stage 1](#stage-1--frozen-comparison-at-16-and-64-drawers),
with nothing in it changed. A stream arrives at the first check on the
doubling grid from which its error stays below the target. Most means more
than 15 of 30, a failed run counts as a miss, and medians are over the
streams that arrive. Two cases were left open there and are settled here. A
cell that arrives on most streams, but takes more than twice as long as the
handed items, does not make keeping fail. Exactly 15 arrivals are neither
most arriving nor most missing, so where no line of the rule applies there
is no verdict.

**Result.** Here are the [verdicts](../runs/e2-fresh/verdict.json) beside
those of the first series, which this one does not change.

| Drawers | Series | Keeping | Finding with at most N/2 items | Finding with at most 2N items |
|---|---|---|---|---|
| 16 | First | Fails | Undecided | Not judged |
| 16 | **Fresh** | **Fails** | **Fails** | **Holds** |
| 64 | First | No verdict | Undecided | Not judged |
| 64 | **Fresh** | **Holds** | **Fails** | **Holds** |

All 360 runs finished and none failed. Handed items now reach the target on
every stream at both sizes. Each entry gives [arrivals](../runs/e2-fresh/table.csv)
out of 30 and median T in steps among them. A dash means no median.

| Drawers | Arm | Doubling grid | Finer grid |
|---|---|---|---|
| 16 | Handed items | 30, 128,000 | 30, 107,635 |
| 16 | Found, at most 8 | 0, — | 0, — |
| 16 | Found, at most 32 | 30, 256,000 | 30, 181,019 |
| 16 | Trace cell | 30, 256,000 | 30, 215,269 |
| 16 | GRU | 25, 1,024,000 | 25, 608,874 |
| 16 | Exact beliefs | 30, 32,000 | 30, 26,909 |
| 64 | Handed items | 30, 2,048,000 | 30, 1,448,155 |
| 64 | Found, at most 32 | 14, 4,096,000 | 14, 2,896,309 |
| 64 | Found, at most 128 | 30, 4,096,000 | 30, 2,435,496 |
| 64 | Trace cell | 0, — | 0, — |
| 64 | GRU | 0, — | 0, — |
| 64 | Exact beliefs | 30, 512,000 | 30, 362,039 |

The mean error over the last 10,000 steps, by kind of cause. Coins have
nothing to learn, so theirs is noise. The target is about 0.0063 at 16
drawers and 0.0064 at 64.

| Drawers | Arm | Conventions | Sticking | Coins | Overall |
|---|---|---:|---:|---:|---:|
| 16 | Handed items | 0.00073 | 0.00136 | 0.00042 | 0.00081 |
| 16 | Found, at most 8 | 0.00041 | 0.06280 | 0.00041 | 0.01600 |
| 16 | Found, at most 32 | 0.00040 | 0.00105 | 0.00045 | 0.00058 |
| 16 | Trace cell | 0.00046 | 0.00254 | 0.00039 | 0.00096 |
| 16 | GRU | 0.00116 | 0.01508 | 0.00040 | 0.00445 |
| 16 | Exact beliefs | 0.00006 | 0.00028 | 0.00042 | 0.00020 |
| 64 | Handed items | 0.00219 | 0.00528 | 0.00046 | 0.00253 |
| 64 | Found, at most 32 | 0.00071 | 0.02564 | 0.00067 | 0.00693 |
| 64 | Found, at most 128 | 0.00072 | 0.00249 | 0.00085 | 0.00119 |
| 64 | Trace cell | 0.00097 | 0.05271 | 0.00048 | 0.01378 |
| 64 | GRU | 0.04089 | 0.08186 | 0.00043 | 0.04102 |
| 64 | Exact beliefs | 0.00127 | 0.00210 | 0.00047 | 0.00128 |

**Three of the six fresh verdicts sit exactly at a limit, and a fourth is
one stream from another answer.**

- *Keeping at 16 drawers fails on a tie.* The trace cell takes 256,000 steps
  and handed items 128,000. That is exactly twice, the most the rule allows
  it. On the finer grid the ratio of medians is 2.00 as well, and 21 of 30
  streams stay within twice. The first series failed keeping there because
  the handed items never arrived. Now they always do, and they end with a
  little less error than the trace cell.
- *Finding with at most 2N items holds at exactly twice, at both sizes.* At
  16 drawers every stream takes twice the handed items' time. At 64 it is 19
  of 30, and the other 11 arrive together with the handed items. The finer
  grid leaves some slack, with a ratio of 1.68 at both sizes.
- *Finding with at most N/2 items fails at 64 drawers by one stream.* 16 of
  30 miss, the fewest that count as most. With 15 there would be no verdict.
  At 16 drawers all 30 miss.

**The limit separates the two verdicts on finding.** The learner makes the
same items in the same order under both limits. The smaller one only cuts
them short. These are [means per stream](../runs/e2-fresh/table.csv).

| Drawers | Limit | Items | Copies | Causes covered | Causes missed | Requests refused | Handles refused |
|---|---:|---:|---:|---:|---:|---:|---:|
| 16 | 8 | 8.0 | 5.2 | 2.8 of 6 | 3.2 | 6,566 | 15.5 |
| 16 | 32 | 18.8 | 12.8 | 6 of 6 | 0 | 0 | 0 |
| 64 | 32 | 32.0 | 12.3 | 19.7 of 24 | 4.3 | 25,588 | 13.5 |
| 64 | 128 | 42.4 | 18.4 | 24 of 24 | 0 | 0 | 0 |

The conventions show themselves first, and the learner makes several items
for each before the first of them has learned enough to explain the rest. At
the smaller limit these copies use up the room, and every cause left out is a
sticking drawer. An item is never removed, so none of them can come in
later. No coin gets an item under either limit.

What the learner does keep, it learns well. On conventions the narrow arm is
as good as the wide one. A sticking drawer left out has an error of about
0.08, that of a constant answer. So the
[number of causes left out](../runs/e2-fresh/seeds.csv) decides which streams
arrive at 64: all ten with two or three, four of the eleven with four, and
none of the nine with more.

**Against a memory of N/2 channels** the picture is another one. The verdict
sets found items beside handed ones and says nothing about the cells. With as
many slots as the cells have channels, found items lose to both cells at 16
drawers. At 64 they do better than either, although most streams miss. They
arrive on 14 streams and the cells on none, and their mean error is 0.00693
against 0.01378 for the trace cell and 0.04102 for the GRU. Copies are what
they lose by. About two thirds of the 8 slots at 16 and a third of the 32 at
64 go to them. Given room, the learner fills 15 to 24 slots at 16 and 38 to 49
at 64, and finds everything.

The weights differ more than the slots. These are means at the end of a run.

| Drawers | Arm | Weights in the state | Reserved for it | Weights in the heads | Weights in the creation test, at the start |
|---|---|---:|---:|---:|---:|
| 16 | Handed items | 108 | 1,040 | 224 | 0 |
| 16 | Found, at most 8 | 252 | 1,040 | 288 | 7,264 |
| 16 | Found, at most 32 | 459 | 4,160 | 634 | 7,264 |
| 16 | Trace cell | 1,040 | 1,040 | 288 | 0 |
| 16 | GRU | 1,752 | 1,752 | 288 | 0 |
| 16 | Exact beliefs | 0 | 0 | 224 | 0 |
| 64 | Handed items | 432 | 16,448 | 3,200 | 0 |
| 64 | Found, at most 32 | 728 | 16,448 | 4,224 | 115,072 |
| 64 | Found, at most 128 | 835 | 65,792 | 5,551 | 115,072 |
| 64 | Trace cell | 16,448 | 16,448 | 4,224 | 0 |
| 64 | GRU | 27,744 | 27,744 | 4,224 | 0 |
| 64 | Exact beliefs | 0 | 0 | 3,200 | 0 |

An item in use needs few weights, because it shares one line among all the
pulls that do not concern it. The search for items is what costs: at 64
drawers its test starts with four times the weights of the larger cell.

**With room for copies** found items at 16 drawers arrive at the same check
as the trace cell and at a quarter of the GRU's time. On the finer grid the
trace cell takes [1.19 times](../runs/e2-fresh/ratios.csv) as long as they
do. At 64 drawers they arrive on all 30 streams and the cells on none.
There the trace cell learns the conventions, with an error of 0.00097, and
only part of the sticking drawers, with 0.053. The GRU learns neither well.
The rule draws no verdict from any comparison of found items with the
cells.

**What this means next.**

- **Can a learner invent the state it needs?** In this world, yes, if it may
  keep more items than there are causes. It takes up to twice as long as a
  learner that is handed them. This learner was developed on this world, on
  other streams. The cells kept the steps chosen for the first series and got
  no such work, so their miss at 64 speaks for these two cells as they are.
- **Copies are what stands in the way at equal width.** A learner that
  noticed that two items say the same, or gave up one for a new cause, might
  do with N/2. No run here says so. A [later study](#can-a-learner-manage-with-n2-items)
  does.
- **For 256 drawers.** The causes take 3N/8 of the N/2 slots, which leaves
  room for 2 copies at 16 drawers, 8 at 64 and 32 at 256. The learner made
  12.8 and 18.4 with room to spare. If copies go on growing more slowly than
  the room, the smaller limit may pinch less there. With the larger limit
  19 of 30 runs at 64 arrive only at the last check of the doubling grid,
  though all 30 are there by 2,435,496 steps on the finer one. If more time
  per drawer is needed at 256, that check may come too early for most and
  finding could fail. Neither is decided here, and neither is dropping items.

### Can a learner manage with N/2 items?

**Yes, at 16 and at 64 drawers, if it drops the items it has already.** On
[ten fresh streams](../runs/e2-copies/seeds.csv) at each size, a learner that
may keep at most N/2 items ends with exactly one item for every cause and
reaches the target on all ten. At 16 drawers it takes twice the handed items'
median time on the doubling grid, and at 64 the same time. The
[learner before it](#do-the-verdicts-change-on-fresh-streams) covers every
cause on no stream under this limit. The verdicts of that series do not
change. They need fresh seeds, and these ten do not make a new verdict.

**The rule.** An item first watches 1,024 pulls of its handle, then looks once
and chooses the pulls that matter to it. From then on it *speaks for* those
pulls.

- A handle that an item speaks for gets no item of its own.
- An item that is still watching at such a handle is removed at once. Its
  place is free from the next check on.

The learner reads only its own items' choices. It does not see which handles
share a cause.

**Removing an item disturbs nothing.** An item that watches has always answered
one half. So half of its weight goes to the bias in every head, and in every
prediction that the creation test fits. No answer changes, no step starts
again and no evidence is lost. The handle gets a new creation test. That test
starts from nothing but the handle's last pull, and it stays silent for as long
as an item speaks for the handle. An item that has looked and stayed is never
removed.

**What the rule assumes.** Causes share no pulls. A pull that tells an item
about its cause has an outcome that depends on that cause alone. The workshop
is built that way. Where a pull belongs to two causes, the rule could leave one
of them without an item.

**Protocol.** We built two forms. *First* is the rule above. *Both* waits
until the second item has looked too, and removes it if each of the two chose
the other's handle. It assumes a little less and frees the places later. The
[settings](../runs/e2-copies/settings.json) fixed how to choose between them
before their runs. On seeds 20031 to 20033, with at most N/2 items, both forms
covered every cause and arrived on all six streams, and neither removed an item
that was no copy. First took 0.92 of the time of both on the finer grid, where
0.95 was asked, so [first was chosen](../runs/e2-copies/selection.json). Then
the choice and the program were committed, and the arms below ran on seeds
**20231 to 20240** at both sizes. Everything else is as in the fresh series.

The test has two conditions at each size. At the end every cause has an item
that has looked, on more than half the streams. And more than half the streams
arrive, with a median on the doubling grid of at most twice the handed items'.

**Result.** The rule [meets both](../runs/e2-copies/verdict.json) at both sizes.
Each entry gives [figures](../runs/e2-copies/table.csv) over ten streams. The
target is about 0.0063 at 16 drawers and 0.0064 at 64.

| Drawers | Items | Limit | All causes covered | Arrived | Median, doubling grid | Median, finer grid | Error at the end |
|---|---|---:|---:|---:|---:|---:|---:|
| 16 | Handed | 8 | 10 | 10 | 128,000 | 107,635 | 0.00079 |
| 16 | Found, copies kept | 8 | 0 | 1 | 512,000 | 724,077 | 0.01645 |
| 16 | **Found, copies removed** | 8 | 10 | 10 | 256,000 | 181,019 | 0.00083 |
| 16 | Found, copies kept | 32 | 10 | 10 | 256,000 | 181,019 | 0.00061 |
| 16 | Found, copies removed | 32 | 10 | 10 | 256,000 | 166,619 | 0.00082 |
| 64 | Handed | 32 | 10 | 10 | 2,048,000 | 1,448,155 | 0.00261 |
| 64 | Found, copies kept | 32 | 0 | 5 | 4,096,000 | 2,435,496 | 0.00655 |
| 64 | **Found, copies removed** | 32 | 10 | 10 | 2,048,000 | 2,048,000 | 0.00145 |
| 64 | Found, copies kept | 128 | 10 | 10 | 4,096,000 | 2,435,496 | 0.00118 |
| 64 | Found, copies removed | 128 | 10 | 10 | 2,048,000 | 2,048,000 | 0.00145 |

**What was made and what went.** Means per stream, except the last column,
which counts [removed items](../runs/e2-copies/removals.csv) over all ten.

| Drawers | Limit | Items made | Copies made | Removed | Left at the end | Most at once | Removed, but no copy |
|---|---:|---:|---:|---:|---:|---:|---:|
| 16 | 8 | 15.6 | 9.6 | 9.6 | 6 | 7.8 | 0 of 96 |
| 16 | 32 | 16.3 | 10.3 | 10.3 | 6 | 10.5 | 0 of 103 |
| 64 | 32 | 32.1 | 8.1 | 8.1 | 24 | 25.1 | 0 of 81 |
| 64 | 128 | 32.1 | 8.1 | 8.1 | 24 | 25.1 | 0 of 81 |

Every copy went, and nothing else did. At 64 drawers the rule prevents most of
the rest. Copies kept make 18.3 items too many with room to spare, and here
only 8.1 are made. On average 15 handles a stream passed the creation test
while an item spoke for them.

**A weak point that these runs did not test.** A pull chosen by mistake
silences a handle that needs its own item. No item in the found arms chose a
wrong pull or missed one, and four handed items chose one pull too many.
[Planted mistakes](#can-dropping-spare-copies-lose-a-cause) show what then happens.

**Where the time goes.** These are [medians](../runs/e2-copies/times.csv) over
the ten streams, for the cause whose item looks last.

| Drawers | Items | Limit | First look of any item | Last cause's item admitted | Its look | Arrival, finer grid |
|---|---|---:|---:|---:|---:|---:|
| 16 | Found, copies removed | 8 | 51,787 | 92,000 | 124,903 | 181,019 |
| 16 | Found, copies kept | 32 | 51,787 | 100,000 | 132,973 | 181,019 |
| 64 | Found, copies removed | 32 | 202,651 | 1,409,000 | 1,545,256 | 2,048,000 |
| 64 | Found, copies kept | 128 | 202,651 | 1,775,500 | 1,905,088 | 2,435,496 |

- **At 16 drawers** the limit binds mostly early. On seven of ten streams the
  eight places are full by step 36,000, before any item has looked. The first
  looks then free some of them. The tie with the limit of the test is mostly
  one of the coarse grid. On the finer one the
  ratio of medians is [1.68](../runs/e2-copies/ratios.csv). At twice the
  handed items' time the error is at most 0.0032 on every stream, half of the
  target.
- **At 64 drawers** the limit never binds. Runs under both limits are the same
  to the last digit. The rule is also faster there. Each step at which items
  arrive empties the evidence of all waiting handles, and there are 24 such
  steps in place of 31. A likely effect is that the last cause gets its item
  about 370,000 pulls sooner. Eight of ten streams arrive together with the
  handed items.

**With at most 2N items** the rule passes the same test. It leaves 6 and 24
items in place of 20.1 and 42.3. The error at the end is a little higher, 0.00082
against 0.00061 at 16 and 0.00145 against 0.00118 at 64. Both are far below
the target. We did not look for the reason. Fewer arrivals of items also mean
fewer fresh starts for the heads, which helped before.

**What this means next.**

- **At equal width.** With as many slots as the cells have channels, found
  items now reach the target on these streams at both sizes. A new verdict on
  finding with N/2 items would need its own confirmation series.
- **For a world that changes.** Add `copies=first` to the command of a residual
  source in `bin/e2.ml`. A handle's test comes back when its item is removed,
  but stays silent while an item speaks for it. Silence follows the items that
  are alive. So if a later rule removes an item that has learned, the handles
  it spoke for may ask again from the next check on, once their tests pass. An
  item whose cause has changed keeps speaking for its old pulls until then.
  Taking out an item that has learned also changes predictions, which removing
  a watching one does not. That case has not been tried.
- **For 256 drawers.** The room that N/2 leaves grows with the world, and at 64
  the rule needed at most two places more than there are causes. No run here
  says what happens at 256.

### Can dropping spare copies lose a cause?

**Not by one mistake, in 258 trials at 16 drawers and 39 at 64. Another handle of the
cause took over each time that the serving one was silenced. Two mistakes on one sticking drawer do
lose it.** This is
exploratory. No verdict changes, and nothing was chosen from it.

**The question.** With [copies removed](#can-a-learner-manage-with-n2-items), an item
speaks for every pull it chose, and a handle that is spoken for gets no item. Say the item
of a convention also chooses a handle of a sticking drawer by chance. It does not follow
that drawer, but the handle is now silent. An item that already watches there goes at once.

**It does happen.** The [series at 256 drawers](#does-finding-hold-at-256-drawers) has two
such items among the 960 with copies removed. In both cases another handle served the cause later.

| Stream | The item of handle | Chose | Which belongs to | At pull | That cause's item | Made at |
|---|---:|---:|---|---:|---:|---:|
| 20305 | 107 | 320 | A sticking drawer | 4,487,398 | 321 | 17,882,000 |
| 20310 | 244 | 92 | A convention | 828,938 | 94 | 8,692,000 |

**Protocol.** We made one item choose one wrong pull at its first look. Then we compared the
run with the same run without the mistake. Up to that look the two are the same. The
labels of a look choose pulls and train nothing, so from there on the item is like one that
made the mistake by itself. The learner has centred heads and at most N/2 items, with
copies removed.

A mistake can matter only if the cause it names has no item that has looked yet. At 16 drawers
we planted all 36 such mistakes on each of the seeds 20031 to 20033. On the ten streams of
`e2-copies` we planted those that name the handle whose item serves the cause in the run without a
mistake. We call this the *serving* handle. At 64 drawers we drew 13 a stream on seeds 20031 to
20033, by a [rule fixed before the runs](../runs/e2-wrong/settings.json).

**Without the removal of stale items.** The wait is how much later the cause gets its first
looked item than without the mistake. The [figures](../runs/e2-wrong/cases.csv) are in pulls.

| Drawers | Cause | Handle named | Planted | Cause lost | Least wait | Median wait | Longest wait |
|---|---|---|---:|---:|---:|---:|---:|
| 16 | Sticking | Serving | 181 | 0 | −1,488 | 16,049 | 80,722 |
| 16 | Convention | Serving | 14 | 0 | 2 | 1,241 | 31,858 |
| 16 | Sticking | Other | 42 | 0 | 0 | 0 | 0 |
| 16 | Convention | Other | 21 | 0 | 0 | 0 | 0 |
| 64 | Sticking | Serving | 18 | 0 | 51,455 | 309,058 | 1,010,642 |
| 64 | Convention | Serving | 12 | 0 | −6,999 | 72,323 | 653,433 |
| 64 | Sticking | Other | 6 | 0 | 0 | 0 | 681,207 |
| 64 | Convention | Other | 3 | 0 | 0 | 0 | 0 |

- **Another handle takes over.** When the serving handle was named, a different handle of the same
  cause got the item in all 225 runs. The named one stays silent to the end.
- **There was time to spare.** The last of these causes had its item after 151,850 of 1,048,576
  pulls at 16 drawers, and after 1,730,347 of 4,194,304 at 64.
- **The wait at 64 drawers is a matter of luck.** Items arrive there about 60,000 pulls apart, and each
  arrival empties the evidence of all waiting handles. A handle that just misses one
  round can miss several more. This also happened once when the named handle was not the serving one.
  The item that errs answers a little differently, and that was enough for the serving handle to miss
  its round.
- **Where an item watched at the serving handle, the wait is longer.** That item goes at once, and
  the cause starts over. The median is 17,217 pulls against 2,962 at 16 drawers, and 341,951 against
  183,238 at 64.

**What it costs in error.** We estimate the mean error over the stream from its scored
blocks. It is 1.05 times as large at 16 drawers and 1.03 times at 64. The error at the end is 1.06 and 1.11 times as large. Much of
this is not the wait. When another handle than the serving one is named, hardly anyone waits,
and the mean error is still 1.04 and 1.02 times as large. That comes from the item that erred. It
keeps an extra line for a pull that tells it nothing. At 16 drawers 97 of 258 runs arrive later, by a factor of at most 1.41 on the
finer grid. At 64 it is 4 of 39, by one check.

**With the removal of stale items the mistake undoes itself, and that costs more at first.** Here an item tests
its pulls again every 1,024 labels. All 297 items that erred went at their next look. The wrong
pull failed there and all their other pulls passed, and the handle could ask again.

| Drawers | Planted | Went | Cause named lost | Cause of the item that erred, without one: least, median, most | Mean error | Error at the end | Arrive later |
|---|---:|---:|---:|---:|---:|---:|---:|
| 16 | 258 | 258 | 0 | 31,962, 46,155, 95,074 | 1.21 times | 0.99 times | 203 |
| 64 | 39 | 39 | 0 | 164,631, 279,978, 1,012,606 | 1.08 times | 1.01 times | 11 |

The errors are again against the same run without the mistake. A sound cause loses its item
and has to be found a second time. In return no trace of the mistake is left at the end.
In one run an item that we had not touched made a mistake of its own. It went too, and its
cause was served again.

**Two mistakes on one drawer.** A sticking drawer has two handles. On each of the seeds 20031 to
20033 we let two items name one each. Without the removal of stale items the drawer had no item at the
end in any of the six runs. The error at the end was 5.8 to 8.0 times as large at 16 drawers and 2.5 to
3.0 times at 64. All six still arrive, since one drawer in 16 or 64 is not enough to
keep the overall error above the target. So look at the causes and not only at the target. With the removal of stale
items the drawer got its item in all six.

This should be very rare. A rough estimate takes the rates below, treats all mistakes as independent and
every wrong pull as equally likely. Then about one stream in 510,000 at 16 drawers loses a
drawer in this way, one in 180,000 at 64 and one in 96,000 at 256. It counts mistakes that come too
late to matter as well. If some handles are named more often than others, it happens more often.
To silence a whole convention takes eight mistakes.

**How natural mistakes differ from ours.** We counted the
[wrong pulls](../runs/e2-wrong/natural.csv) in seven earlier studies of a world that does not change.
No item chose two. They are [rare](../runs/e2-wrong/rates.json).

| Drawers | First looks | Wrong pulls | Streams with one that can matter | Streams with one that names a serving handle |
|---|---:|---:|---:|---:|
| 16 | 1,866 | 7 | 0.5% | 0.2% |
| 64 | 5,733 | 18 | 1.9% | 0.7% |
| 256 | 4,169 | 9 | not counted | not counted |

The last two columns are what the rate gives for the learner here.

- **When they come.** Natural ones come at any look. Late ones mostly name causes that have
  their item already, and then nobody waits. Ours come only while the cause still waits.
- **Which pulls they name.** Of 34 natural ones 19 name a convention, 13 a sticking drawer and 2 a
  coin. A quarter of all handles are coins, and we planted none there, since a coin needs no item.
  More of ours than of theirs name the serving handle, because only there is a wait to be expected.

**What a run takes.** Every record has it. The [means](../runs/e2-wrong/costs.csv) here are over the 32 runs
without a mistake, on mac-studio in OCaml with float64, one process a run and at most two at once. Over the 606 runs
with one, at most four at once, no mean in the table differs from these by more than 4%. A single run can differ
more from the same run without its mistake. It has up to 17% fewer source updates.

| Drawers | Stale items | Readout updates | Source updates | Test fits | Readout weights | Source weights | Test weights | Steps per second | Peak heap |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 16 | Stay | 1,048,576 | 181,242 | 855,633 | 224 | 108 | 6,058 | 293,069 | 4.9 MB |
| 16 | Go | 1,048,576 | 181,242 | 855,633 | 224 | 108 | 6,058 | 289,266 | 4.9 MB |
| 64 | Stay | 4,194,304 | 631,361 | 3,536,536 | 3,200 | 432 | 95,992 | 82,418 | 21.6 MB |
| 64 | Go | 4,194,304 | 631,361 | 3,536,536 | 3,200 | 432 | 95,992 | 81,564 | 21.6 MB |

Without a mistake no item goes by its own look, so the two learners do the same updates. The counts that
the removal keeps are 780 more numbers at 16 drawers and 12,336 at 64.

**Was it foreseen?** [Mostly](../runs/e2-wrong/settings.json). We expected no loss by one mistake, the
loss by two, and the higher price of removing items. The wait for a sticking drawer at
64 drawers is longer than the 60,000 to 250,000 pulls we expected. We also
expected a mistake that names another handle to cost about nothing. It makes nobody wait as a rule, but the item
that errs costs the same.

**What this means.**

- **In this world one mistake lost no cause within the usual length.** That is what we saw in 297
  trials, and no guarantee. A free handle can still get the item, but it has to pass its test, get a
  place and collect 1,024 labels in time. On stream 20033 at 64 drawers a
  [mistake](../runs/e2-wrong/64-20033/kept-46x91.json) put the first looked item of a cause off from
  pull 503,663 to pull 1,514,305. A shorter stream would have ended without it.
- **Silencing every handle is one sure way to lose a cause.** The six runs with two mistakes show it. They
  do not show that it is the only way.
- **Where causes share pulls, this may happen without a mistake.** A shared pull does tell an
  item about its cause, so we expect it to pass most looks. If an item chooses it and it goes on
  passing, the removal of stale items does not help, and the other cause cannot use that handle. If all
  handles of a cause are shared, it can then be left without an item. No run here tests that.
- **Not covered.** 256 drawers, a world that changes, an item that misses a pull, and the
  [faster search](#can-the-learner-search-for-several-items-at-once). That search uses the same rule
  about who may ask, so a free handle can take over there too, but no run shows how soon. The cases on one stream are also not
  independent, and at 64 drawers there are three streams.

### Does the learner reach the target at 256 drawers?

**Not at four times the usual length, even when it is handed its items. The
items are good. The heads that read them learn too slowly at this size.** This
is a first look on [three development streams](../runs/e2-look/lengths.csv). It
gives no verdict. The [next study](#why-do-accurate-items-miss-at-256-drawers) finds the
cause and removes it.

**Protocol.** Use the learner of the [fresh series](#do-the-verdicts-change-on-fresh-streams)
with its [settings](../runs/e2-look/settings.json) unchanged, on seeds 20031 to
20033. Each stream has 262,144 pulls per drawer, 67,108,864 in all. That is
four times the usual length. Run exact beliefs and handed items first. Run
found items only if the handed items arrive on most streams. They arrive on
none, so **no found item ran**, and the two trained cells were left out from
the start.

A run never looks at its own length while it learns. So a long one also shows
what a shorter one would have shown. The table gives the last check on the
doubling grid that fits each length. Errors are means over the three streams
and the 10,000 pulls of that check. The target is about 0.0064.

| Pulls per drawer | Source | Conventions | Sticking | Overall | Below at this check | First check of the doubling grid, finer grid |
|---|---|---:|---:|---:|---:|---|
| 65,536 (usual) | Exact beliefs | 0.00547 | 0.01836 | 0.00751 | 0 of 3 | — |
| 65,536 (usual) | Handed items | 0.02659 | 0.05058 | 0.02605 | 0 of 3 | — |
| 131,072 | Exact beliefs | 0.00304 | 0.01371 | 0.00506 | 3 of 3 | 32,768,000, 23,170,475 to 27,554,494 |
| 131,072 | Handed items | 0.01307 | 0.03787 | 0.01607 | 0 of 3 | — |
| 262,144 | Exact beliefs | 0.00183 | 0.01015 | 0.00353 | 3 of 3 | The same |
| 262,144 | Handed items | 0.00639 | 0.02745 | 0.01010 | 0 of 3 | — |

**The usual length is too short here even for exact beliefs.** With 65,536
pulls per drawer they miss on all three streams. They arrive at the check at
32,768,000 pulls, and the usual stream ends at 16,777,216. On the same seeds
they arrive at 32,000 pulls at 16 drawers and at 512,000 at 64, and
[handed items](../runs/e2-fresh/trial-seeds.csv) at 128,000 and 2,048,000.
From 16 to 64 drawers the arrival of exact beliefs on the finer grid grew about
13 times. From 64 to 256 it grew about 64 times.

**An item does learn the slower recovery.** At 256 drawers a sticking drawer
takes four times as many pulls to refill as at 64. The table looks at the handed
items themselves, before any head reads them. It gives their mean squared error
by the [time since the last pull](../runs/e2-look/gaps.csv) of the drawer, over
the last 512 × N pulls of each length.

| Pulls since the last one | 16 drawers, usual length | 64, usual | 256, usual | 256, four times |
|---|---:|---:|---:|---:|
| Up to N/4 | 0.00265 | 0.00123 | 0.00123 | 0.00049 |
| N/4 to N/2 | 0.00173 | 0.00075 | 0.00107 | 0.00036 |
| N/2 to N | 0.00098 | 0.00051 | 0.00130 | 0.00035 |
| N to 2N | 0.00033 | 0.00032 | 0.00120 | 0.00025 |
| 2N to 4N | 0.00021 | 0.00050 | 0.00209 | 0.00057 |
| Over 4N | 0.00047 | 0.00045 | 0.00111 | 0.00028 |

At four times the usual length the items at 256 are about as good as those at
64. More than 4N pulls after the last one they answer 0.992 on average, where
the exact belief is 0.991. At the usual length they are two to four times worse than at
64 in the later part of the recovery, but still far below the target.

**Which stage gets enough examples.** All figures are for the
[288 handed items](../runs/e2-look/items.csv).

- *The look at which pulls matter does.* It had at least 34 examples of each
  outcome of each pull that matters, against 39 at 64 drawers. It missed no
  such pull and added one that does not matter.
- *The shared line does.* Every item trained on at least 128,825 labels in
  all. A handle gets the same number of labels per 65,536 pulls per drawer at
  every size.
- *The lines for the pulls that matter get few.* An item keeps one for each
  outcome of such a pull, and it learns only from a label that comes right after
  that pull. This is four times rarer at 256 drawers than at 64. The line with
  the fewest had 10 to 36 labels at the usual length and 84 to 138 at four
  times that. At 64 drawers it is 93 to 129. The figures above show that the
  items manage with this.
- *The heads seem not to.* They get as many labels per 65,536 pulls per drawer as
  at 16 drawers, and at the end they are still far from what the items know.

So the miss is in the heads. On sticking drawers the items are off by 0.00037 at
the end and the heads that read them by 0.02807. On conventions it is 0.00054
and 0.00638. It is not noise: on coins, which have nothing to learn, the error
is 0.00015.

**Why the heads may be slow.** We worked this out after seeing the errors, and no
run has tested it. After k labels a head learns with a step of
0.1/(1 + k/1,000), divided by the squared length of its input. The input reads
every cause at once, so with exact beliefs its mean squared length is 3.3 at 16
drawers, 10.1 at 64 and 37.3 at 256. The heads get no more labels for it. So the
same labels move a head about eleven times less at 256 drawers than at 16.

One can compute what error [such a step alone](../runs/e2-look/heads.csv) leaves.
Start a head at one half, feed it exact beliefs and follow the mean of its
updates. This takes the beliefs as independent, uses the mean squared length and
leaves out noise. Nothing is fitted to the runs. Beside it is the error measured
with exact beliefs.

| Drawers | Pulls | Conventions: step alone, measured | Sticking: step alone, measured |
|---|---:|---:|---:|
| 16 | 1,024,000 | 0.00000, 0.00006 | 0.00001, 0.00024 |
| 64 | 4,096,000 | 0.00128, 0.00123 | 0.00190, 0.00203 |
| 256 | 4,096,000 | 0.01818, 0.02111 | 0.03178, 0.03280 |
| 256 | 16,384,000 | 0.00484, 0.00547 | 0.01823, 0.01836 |
| 256 | 65,536,000 | 0.00174, 0.00183 | 0.01036, 0.01015 |

At 64 and 256 drawers the step alone accounts for nearly all of the error that
exact beliefs leave. At 16 it leaves next to none, and the rest is likely noise.

Handed items end with about three times the error of exact beliefs on both
kinds. Their heads have the same step. But the items need several million pulls
to become accurate, and by then a head's step has shrunk more than tenfold.

**A longer stream alone may not bring the handed items in.** From the check at
32,768,000 pulls to the one at 65,536,000 their error on conventions fell to
0.49 of what it was, and on sticking drawers to 0.72. If each further doubling
did the same, they would stand at about 0.0065 at the last check of a stream
twice as long again, just above the target, and near 0.0044 after another
doubling. The heads slow down as they go, so this is more likely too hopeful than
too gloomy.

**What a full series would cost.** The table gives core-hours for ten seeds at
each length, without the two cells. What it says of arrival in the last two rows
is the estimate above and not a run.

| Pulls per drawer | Exact beliefs | Handed items | Hours, these two | Found, at most N/2 | Found, at most 2N | Hours, all four |
|---|---|---|---:|---:|---:|---:|
| 65,536 (usual) | Miss | Miss | 1 | 3 | 5 | 9 |
| 131,072 | Arrive | Miss | 2 | 6 | 9 | 17 |
| 262,144 | Arrive | Miss | 3 | 11 | 19 | 33 |
| 524,288 | Would arrive | Too close to call | 5 | 22 | 37 | 64 |
| 1,048,576 | Would arrive | Would arrive | 10 | 44 | 73 | 127 |

Only the 3 hours for the first two sources at 262,144 rest on whole runs. The
other figures for these two follow from the time that each further pull took. The
found arms never ran at any of these lengths. Their hours come from two short
timing runs of each on one seed, of 1,048,576 and 4,194,304 pulls, which were not
kept. We carried on the time per pull between the two. An
[earlier estimate](https://github.com/lukstafi/deep-schema/pull/97) from shorter
runs gives 23 hours for the two found arms at 262,144, where this table has 30.
The timing runs had made only 18 items when they ended, and other work shared the
machine. So the found arms may cost a third more or less than this, and the
longer the stream, the less sure the figure.

**What this leaves open.**

- **Whether found items reach the target at 256.** The next study lets them run. The
  stage 1 rule judges finding
  only where handed items arrive. How many copies there are, which causes are
  missed and whether N/2 items suffice were not seen either. Two things pull in
  opposite directions. The heads start their step again at each admission, which
  might help them here. But the creation test needs 512 labels of a handle,
  about 262,000 pulls, and collects them anew after each admission.
- **Whether the heads' step is the cause.** The
  [next study](#why-do-accurate-items-miss-at-256-drawers) tests it at all three sizes. It is.
- **How far three streams reach.** They agree closely: the handed items end
  between 0.01023 and 0.01027. So other streams of this world would very likely
  miss at this length too. These seeds were also used for earlier choices, all
  of them at 16 and 64 drawers. Nothing here speaks for another learner, for the
  trained cells or for a verdict.

### Why do accurate items miss at 256 drawers?

**The step of the heads causes the miss.** A head now learns on each input less
its running mean. With this one change the handed items reach the target at 256
drawers on all three development streams, on two of them just within the usual
length. Nothing gets worse at 16 and 64. Items that the learner finds itself reach the target at 256
drawers too, within twice the usual length at a limit of N/2. This is exploratory
and gives no verdict.

**The step.** A head's step is divided by the squared length of its input. Much of
that length says nothing. An item moves between zero and one, and its mean is about
one half. That mean alone adds a quarter to the squared length, for every item and in
every head. At 256 drawers the 96 items add 24 in this way, out of 37. What a head has
to learn from is only how far an item moves from its mean.

So a *centred* head takes the mean of each input out before it learns, and divides
by the squared length of what is left.

| Drawers | Mean squared length, today | Centred |
|---|---:|---:|
| 16 | 3.3 | 1.7 |
| 64 | 10.1 | 4.0 |
| 256 | 37.3 | 13.2 |

The mean is the plain average since the input took its place. The change has no
number to choose, for any size. The step still starts at 0.1, shrinks with a head's
labels as before and starts again when items arrive. The weights still read the
plain inputs, so no answer moves when a mean does. An item that still watches
answers one half all the time. Centred, it adds nothing to the length and gets no
weight.

**Protocol.** Everything ran on seeds 20031 to 20033, with the learner and the
lengths used before. The [rules](../runs/e2-centre/settings.json) and the
predictions were written down before the runs. Each step had to pass before the next
one ran: exact beliefs at 256, then handed items, then found items. On one stream
the items are the same under both steps to the last digit, and the runner refuses a
difference. So only the heads can explain a change.

**Result at 256 drawers.** [Errors](../runs/e2-centre/lengths.csv) are means over
three streams at the last check of the doubling grid that fits. The target is about
0.0064. The usual length is 65,536 pulls per drawer.

| Pulls per drawer | Source | Step | Conventions | Sticking | Overall | Below at this check |
|---|---|---|---:|---:|---:|---:|
| 65,536 | Exact beliefs | Today | 0.00547 | 0.01836 | 0.00751 | 0 of 3 |
| 65,536 | Exact beliefs | **Centred** | 0.00015 | 0.00157 | 0.00066 | 3 of 3 |
| 65,536 | Handed items | Today | 0.02659 | 0.05058 | 0.02605 | 0 of 3 |
| 65,536 | Handed items | **Centred** | 0.00205 | 0.02028 | 0.00627 | 2 of 3 |
| 262,144 | Exact beliefs | Today | 0.00183 | 0.01015 | 0.00353 | 3 of 3 |
| 262,144 | Exact beliefs | **Centred** | 0.00004 | 0.00034 | 0.00016 | 3 of 3 |
| 262,144 | Handed items | Today | 0.00639 | 0.02745 | 0.01010 | 0 of 3 |
| 262,144 | Handed items | **Centred** | 0.00064 | 0.00390 | 0.00135 | 3 of 3 |

On the doubling grid exact beliefs arrive at 2,048,000 pulls, where they took
32,768,000 before. Handed items arrive at 16,384,000 pulls on two streams and at
32,768,000 on the third. At the first of these checks they stand at 0.0061 to
0.0065, so the usual length is just about enough for them and leaves no room.

**Was it foreseen?** Mostly. The calculation of the
[first look](#does-the-learner-reach-the-target-at-256-drawers) follows a head's
step alone and leaves out noise. For centred heads with exact beliefs it
[gave](../runs/e2-centre/predicted.csv) 0.0010 on sticking drawers at the usual
length, and the runs gave 0.0016. For handed items one has to guess how long a head
learns nothing because its items are not ready. We guessed 2 to 4 million pulls, which
gives 0.0076 to 0.0158 there. The runs gave 0.0203. So handed items gain a little less
than foreseen. We did not look for the reason.

**At 16 and 64 drawers** nothing had to get worse. Each ratio is a geometric mean over
the three streams, centred over today, and at most 1.1 was
[allowed](../runs/e2-centre/verdict.json). Times are medians in pulls.

| Drawers | Items | Final error | Second half | Arrival, doubling grid: today, centred | Finer grid: today, centred |
|---|---|---:|---:|---:|---:|
| 16 | Handed | 0.96 | 0.91 | 128,000, 128,000 | 107,635, 76,109 |
| 16 | Found, at most N/2, copies removed | 0.98 | 0.95 | 256,000, 128,000 | 152,219, 128,000 |
| 16 | Found, at most 2N | 1.02 | 0.98 | 256,000, 256,000 | 181,019, 152,219 |
| 64 | Handed | 0.29 | 0.26 | 2,048,000, 1,024,000 | 1,722,156, 724,077 |
| 64 | Found, at most N/2, copies removed | 0.54 | 0.52 | 2,048,000, 2,048,000 | 2,048,000, 1,722,156 |
| 64 | Found, at most 2N | 0.71 | 0.69 | 4,096,000, 4,096,000 | 2,435,496, 2,435,496 |

All 18 centred runs arrive. At 64 drawers the handed items gain far more than the
found ones, which wait for their last item and not for their heads. That matters for
the [stage 1 rule](#stage-1--frozen-comparison-at-16-and-64-drawers), which allows
found items twice the handed items' time. With today's step the medians at 2N stand
at exactly two. With centred heads they would stand at four on these three streams.

**The learner's own items at 256 drawers.** They arrive on all three streams at both
limits. Found items never ran there with today's step, so these runs do not say how
much of this the centring gave.

| Pulls per drawer | At most | Conventions | Sticking | Overall | Below at this check | Causes without an item |
|---|---|---:|---:|---:|---:|---|
| 65,536 | N/2, copies removed | 0.00788 | 0.07396 | 0.02510 | 0 of 3 | 22 to 28 of 96 |
| 65,536 | 2N | 0.00809 | 0.08363 | 0.02764 | 0 of 3 | 36 to 43 of 96 |
| 131,072 | N/2, copies removed | 0.00088 | 0.00730 | 0.00258 | 3 of 3 | None |
| 131,072 | 2N | 0.00154 | 0.01519 | 0.00629 | 2 of 3 | None |
| 262,144 | N/2, copies removed | 0.00062 | 0.00159 | 0.00079 | 3 of 3 | None |
| 262,144 | 2N | 0.00055 | 0.00099 | 0.00064 | 3 of 3 | None |

- **At most N/2, copies removed.** All three streams arrive at 32,768,000 pulls on the
  doubling grid and at 27,554,494 on the finer one. They end with exactly one item for
  each of the 96 causes. The learner made 105 to 108 items and removed the 9 to 12
  copies. It removed nothing else, and the limit of 128 never turned an item away.
- **At most 2N.** Two streams arrive at 32,768,000 pulls and one at 65,536,000. They
  end with 139 to 153 items, 43 to 57 of them copies.

**Now the search for items sets the pace.** Whenever an item arrives, every waiting
handle collects its evidence anew, and it needs 512 labels. All handles share the
pulls, so that takes about 1,024 × N of them. Items therefore come one after another. The
[median time between two arrivals](../runs/e2-centre/seeds.csv) is 0.9 to 1.04 times
1,024 × N at all three sizes, and at 256 drawers it is about 237,000 pulls. The number
of steps at which items arrive grows with the causes: 4 or 5 at 16 drawers, 21 to 25
at 64 and 94 to 101 at 256, with copies removed. So the last cause gets its item only
after 22 to 24 million pulls, and both factors grow with N. With copies kept there are
126 to 141 such steps, and the last cause waits for 29 to 32 million. After that the
heads are quick.

**The creation test has a long input too.** A waiting handle fits its outcome from
the items before it asks what they miss, by the same kind of step. Two things keep it
from using a new item.

- *The item has nothing to say yet.* It answers one half until it has watched 1,024
  pulls of its own handle, about 524,000 pulls at 256 drawers. That is about two
  windows of evidence, and more items arrive meanwhile. The step is not to blame for
  this wait, which the test has at every size.
- *Then the step is small.* Suppose an item already knows its cause. By the
  [calculation](../runs/e2-centre/window.csv) a waiting handle's fit would take up 90% of a
  convention item's weight within 512 labels at 16 drawers, 57% at 64 and 21% at 256.
  For a sticking drawer's item it would be 57%, 28% and 9%.

The second fit, on the handle's history, is spared the small step, because the length
of its input has a bound that does not grow with N. We left the test alone, since the
found items arrive without a change. We had expected more copies at 256 for the second
reason, and with copies removed that did not happen. The learner made 9 to 12 for 96
causes, against 5 to 11 for 24 at 64 drawers.

**What this means for the length of a run at 256.** The table gives core-hours for ten
seeds with centred heads, without the two trained cells. They are
[scaled](../runs/e2-centre/hours.csv) from the time per pull of the whole runs, with other
work on the machine. Arrival is what these three streams did.

| Pulls per drawer | Exact beliefs | Handed items | Found, at most N/2 | Found, at most 2N | Hours, first two | Hours, all four |
|---|---|---|---|---|---:|---:|
| 65,536 (usual) | Arrive | 2 of 3 | Miss | Miss | 0.6 | 6.4 |
| 131,072 | Arrive | Arrive | Arrive | 2 of 3 | 1.3 | 12.8 |
| 262,144 | Arrive | Arrive | Arrive | Arrive | 2.6 | 25.6 |

At twice the usual length the found items arrive at the last check of the doubling
grid. At most 2N items then stand at 0.0063 on average, with the target at 0.0064. So
that length has no room at this limit. No length is chosen here. The
[series](#does-finding-hold-at-256-drawers) later took four times the usual one.

**What this leaves open.**

- **Which step a series should use.** The verdicts at 16 and 64 drawers rest on
  today's step, and they stand. A series with centred heads would give them to every
  source. The trained cells [do not gain](#do-the-trained-cells-gain-from-centred-heads-too)
  from them, and the trace cell does worse at 64 drawers.
- **Whether found items keep within twice the handed items' time.** At 256 drawers
  the medians are 32,768,000 and 16,384,000 pulls at both limits, which is exactly
  two. Heads that learn faster help the handed items most, so the search for items
  counts for more in this ratio. The [series](#does-finding-hold-at-256-drawers) judges it.
- **Whether the search can be faster.** [It can](#can-the-learner-search-for-several-items-at-once), if
  a handle watches while it waits.
- **How far centring goes.** The centred length still grows with N. It pushes the
  problem to larger worlds and does not remove it.
- **A world that changes.** The means do not start again at a change. In the workshop
  [that costs nothing](#do-centred-heads-and-the-removal-of-stale-items-work-together).
- **How far three streams reach.** These seeds were used for earlier choices. Nothing
  here is a verdict.

#### Do the trained cells gain from centred heads too?

**No, and at 64 drawers neither of them reaches the target.** There the trace cell gets
worse with centred heads and ends on average at 3.1 times the target, where today's step leaves it
at 2.0. The GRU stays at more than six times. The
[verdict](#do-the-verdicts-change-on-fresh-streams) that keeping items holds at 64 rests
on the cells missing the target with today's step. On these three streams they miss it with
this one too. This is exploratory, and the verdict stands as it was.

**Protocol.** Both cells ran on seeds 20031 to 20033 at 16 and 64 drawers, with the
lengths, widths and steps of the [fresh series](#do-the-verdicts-change-on-fresh-streams).
Only the heads differ. The [rule](../runs/e2-centre/settings.json) was written down
before the runs. It compares the mean error over the second half of a run, centred over
today, as a geometric mean over the streams.

- **A gain** needs less error on every stream, a lower final error on average and no
  arrival lost. The ratio also has to be clear of a limit. A limit of 1.16 asks for a
  ratio of at most 1/1.16.
- **A loss** is the same the other way round, but arrivals do not count.
- **The limit** is 1.1, or what two sets of three streams can differ by through chance if
  that is more. We took this from how much the 30 fresh streams differ among themselves.
- **An arrival at 64** on two or three streams would mean that the verdict rests on the
  choice of step.

**Result.** The [errors](../runs/e2-centre/cells.csv) are means of the last 10,000 pulls
over the three streams. The target is about 0.0063 at 16 drawers and 0.0064 at 64. Handed
items stand beside the cells for comparison.

| Drawers | Source | Step | Conventions | Sticking | Overall | Arrive, median |
|---|---|---|---:|---:|---:|---|
| 16 | Handed items | Today | 0.00063 | 0.00146 | 0.00076 | 3 of 3, 128,000 |
| 16 | Handed items | Centred | 0.00060 | 0.00140 | 0.00073 | 3 of 3, 128,000 |
| 16 | Trace cell | Today | 0.00046 | 0.00197 | 0.00080 | 3 of 3, 256,000 |
| 16 | Trace cell | **Centred** | 0.00043 | 0.00256 | 0.00094 | 3 of 3, 512,000 |
| 16 | GRU | Today | 0.00113 | 0.01406 | 0.00416 | 2 of 3, 768,000 |
| 16 | GRU | **Centred** | 0.00126 | 0.01976 | 0.00566 | 2 of 3, 768,000 |
| 64 | Handed items | Today | 0.00219 | 0.00531 | 0.00254 | 3 of 3, 2,048,000 |
| 64 | Handed items | Centred | 0.00077 | 0.00098 | 0.00074 | 3 of 3, 1,024,000 |
| 64 | Trace cell | Today | 0.00119 | 0.04758 | 0.01261 | 0 of 3 |
| 64 | Trace cell | **Centred** | 0.00060 | 0.07777 | 0.01985 | 0 of 3 |
| 64 | GRU | Today | 0.03881 | 0.08214 | 0.04005 | 0 of 3 |
| 64 | GRU | **Centred** | 0.04124 | 0.08222 | 0.04128 | 0 of 3 |

The [rule](../runs/e2-centre/cells.json) reads these runs as follows.

| Drawers | Cell | Second-half error, centred over today | On each stream | Limit | Says |
|---|---|---:|---|---:|---|
| 16 | Trace cell | 1.35 | 2.21, 1.49, 0.75 | 1.71 | No clear difference |
| 16 | GRU | 1.38 | 1.47, 1.34, 1.34 | 2.17 | No clear difference |
| 64 | Trace cell | 1.41 | 1.49, 1.40, 1.36 | 1.16 | Loss |
| 64 | GRU | 1.03 | 1.00, 1.04, 1.05 | 1.10 | No clear difference |

**Where the trace cell loses.** At 64 drawers it learns the conventions with either step,
and slightly better with centred heads. The loss is all on the sticking drawers. With
today's step their error is 0.080 after a million pulls and
[then falls](../runs/e2-centre/cells-climb.csv), to 0.065 after two million and 0.048 after
four. With centred heads the mean is still 0.079 after four, close to the 0.08 of a constant
answer. Yet the cell does learn a few drawers. With today's step 9, 8 and 5 of the 16
sticking drawers end below half the constant answer's error on the three streams. With
centred heads it is 1, 0 and 0. For the GRU it is none with either step.

**How close they come.** With centred heads the trace cell ends at 2.8 to 3.3 times the
target at 64 drawers, and the GRU at 6.3 to 6.7 times. With today's step it was 1.8 to 2.1
and 6.2 to 6.3.

**What this does not show.**

- **Why.** A cell learns from the errors of its heads while they learn from its state, so
  a change in one changes the other. The runs compare whole learners and do not say what
  holds the trace cell back.
- **What another step of the cell would do.** Each cell kept the step that was
  [chosen](#steps-chosen-on-the-workshop) with today's heads. We did not choose it again
  for centred ones.
- **A difference at 16 drawers.** Streams differ so much there that three of them can only
  show a large one. The verdict that keeping fails there rests on a trace cell that takes
  exactly twice the handed items' time. Here it takes four times with centred heads, but
  that may be chance.
- **256 drawers.** No cell ran there.

**What this means for a series.** Centred heads help every source with items or exact
beliefs at 64 drawers, and not the cells. If a series gave them to all sources, the
trace cell would probably do worse than it can. A fair one would let each cell keep today's
heads, or choose the cell's step again.

### Does finding hold at 256 drawers?

**Yes, at both limits. On all ten fresh streams the learner finds every item it needs and
reaches the target, and its median time is within twice that of a learner that is handed its
items.** With at most N/2 items the ratio of the medians is 1.61. With at most 2N it is 1.92,
which is only one step of the time grid below the limit, and two of the ten streams take more
than twice as long. No trained cell ran here, so keeping is not judged at this size.

**Protocol.** Everything here was [fixed](../runs/e2-256/settings.json) and pushed before
the first of these streams was made. Use seeds **20301 to 20310** with groups of four.
The maintainer [chose](https://github.com/lukstafi/deep-schema/issues/20#issuecomment-8232278129)
ten streams of 262,144 pulls per drawer, four times the usual length, without the
trained cells. The four sources are those of the
[study before](#why-do-accurate-items-miss-at-256-drawers), and all of them have centred heads.

| Source | Items | At most |
|---|---|---:|
| Exact beliefs | None. The filter's own beliefs | |
| Handed items | One for each of the 96 causes, from the start | 96 |
| Found, at most N/2 | Made by the learner, copies removed | 128 |
| Found, at most 2N | Made by the learner, copies kept | 512 |

**The rule** is that of [stage 1](#stage-1--frozen-comparison-at-16-and-64-drawers) for finding,
at each limit. It is judged if more than 5 of the 10 handed runs arrive. It fails if more
than 5 found runs miss, or if their median time is more than twice the handed items'. Two
points were settled for this series.

- **If exactly 5 found runs arrive, there is no verdict**, even if they are late.
- **More than twice means by more than 2 pulls.** Checks stand at whole pulls. So a check
  one doubling later can be one pull more than twice, as 21,247,419 and 42,494,839.
  Rounding should not decide a tie.

**A finer time grid decides.** The doubling grid can only say 1, 2 or 4. The handed items
cross the target close to one of its checks, so chance could have decided. This series has
16 checks per doubling, and each is 4% later than the one before. The verdict on the doubling
grid stands beside it, because that grid decided at 16 and 64 drawers. The learner does not
see the checks. With them, the program [repeats](../runs/e2-256/replay) the development runs
of the study before in everything else it prints.

**Result.** All 40 runs finished and none failed. Every run arrives. Times are
[medians](../runs/e2-256/ratios.csv) in pulls over the ten streams.

| Source | Arrive | Finer grid, decides | Over handed | Doubling grid | Over handed |
|---|---:|---:|---:|---:|---:|
| Exact beliefs | 10 of 10 | 1,878,024 | | 2,048,000 | |
| Handed items | 10 of 10 | 16,384,000 | | 16,384,000 | |
| Found, at most N/2 | 10 of 10 | 26,386,274 | 1.61 | 32,768,000 | 2.00 |
| Found, at most 2N | 10 of 10 | 31,378,744 | 1.92 | 32,768,000 | 2.00 |

| [Verdict](../runs/e2-256/verdict.json) on finding | Finer grid, decides | Doubling grid |
|---|---|---|
| At most N/2 items | **Holds** | Holds, on a tie |
| At most 2N items | **Holds**, one step below the limit | Holds, on a tie |

- *The two grids agree at both limits.* On the doubling grid both verdicts rest on a tie:
  the medians stand at exactly twice, and only more than twice would fail.
- *At most N/2* has room. Its median is five steps of the finer grid below the limit, and all
  ten streams stay within twice.
- *At most 2N* has little. On eight of the ten streams the learner stays within twice the
  handed items' time, on three of them at exactly twice. On the other two it takes 2.18 times.

**The error that is left**, as means over the [last 10,000 pulls](../runs/e2-256/table.csv). The
target is about 0.0064.

| Source | Conventions | Sticking | Coins | Overall |
|---|---:|---:|---:|---:|
| Exact beliefs | 0.00004 | 0.00033 | 0.00021 | 0.00015 |
| Handed items | 0.00061 | 0.00382 | 0.00020 | 0.00131 |
| Found, at most N/2 | 0.00055 | 0.00142 | 0.00032 | 0.00071 |
| Found, at most 2N | 0.00051 | 0.00087 | 0.00045 | 0.00058 |

Sticking drawers keep the most error with every source. Found items end lower than handed
ones there, although each arrives later. The heads start their step again whenever an item
arrives, which may be why. With handed items none arrives later.

**Items, copies and the last cause.** Each entry is a mean over the ten streams, or a median for
times, with the range in brackets.

| | At most N/2, copies removed | At most 2N |
|---|---|---|
| Items made | 106.4 (104 to 111) | 142.5 (136 to 149) |
| Items at the end | 96 on every stream | 142.5 (136 to 149) |
| Copies among them | 0 | 46.5 (40 to 53) |
| Items removed, all of them copies | 10.4 (8 to 15) | None |
| Steps at which items arrive | 95.6 (89 to 104) | 128.9 (116 to 137) |
| Last cause gets its first item, million pulls | 22.6 (21.1 to 24.6) | 29.4 (26.3 to 31.9) |
| From when that item can be read to arrival, million pulls | 3.2 (2.4 to 3.7) | 2.4 (0.8 to 3.3) |

No cause is left out, no coin gets an item, and neither limit ever turns one away. At twice the
handed items' median time every cause [has an item](../runs/e2-256/deadline.csv) that has
finished watching, on every stream. On the two streams at 2N that take 2.18 times as long as
their own handed items, the last cause gets there only after twice that stream's handed time. So found runs wait for the search and not for the heads: most of their time passes
before the last cause has its item. Copies probably make this longer. The steps at which items arrive
are about 237,000 pulls apart, and with copies kept there are a third more of them.

**Was it foreseen?** These [predictions](../runs/e2-256/settings.json) were fixed with the rule.
Their ranges are for the median of the ten streams, and so are the figures beside them.

| | Predicted | Came out |
|---|---|---|
| Arrivals | All 40 | All 40 |
| Exact beliefs, million pulls | About 1.9 | 1.9 |
| Handed items, million pulls | 16.4 (15.0 to 17.9) | 16.4 |
| Handed items, doubling grid | Most at 16,384,000, the rest at 32,768,000 | 8 and 2 of 10 |
| At most N/2, million pulls | 27 (25 to 29) | 26.4 |
| At most N/2, ratio | About 1.65 | 1.61 |
| At most 2N, million pulls | 33 (31 to 36) | 31.4 |
| At most 2N, ratio | 2.0 (1.85 to 2.2) | 1.92 |
| Verdict at most N/2 | Holds, with a tie on the doubling grid | The same |
| Verdict at most 2N | Close to a coin toss, rather holds, with a tie on the doubling grid | Holds, with that tie |
| Error at the end: handed, N/2, 2N | 0.0013, 0.0008, 0.0006 | 0.0013, 0.0007, 0.0006 |
| Where the error is | More on sticking drawers than on conventions, with every source | The same |
| At most N/2, items at the end and copies among them | 96, none | 96, none |
| At most N/2, copies removed | 9 to 12 | 10.5 |
| At most 2N, items at the end | 139 to 153 | 142 |
| At most 2N, copies among them | 43 to 57 | 46 |
| Last cause gets its item, N/2 and 2N, million pulls | 22 to 24, 29 to 32 | 22.6, 29.4 |

**What this does not say.**

- **Anything about keeping.** It was judged at 16 and 64 drawers only. It fails at 16, where the
  trace cell arrives in exactly twice the handed items' time, and holds at 64, where neither
  cell arrives. At 256 nobody knows whether a trained cell reaches the target. Ten streams of
  both at the usual length alone would take about
  [610 core-hours](https://github.com/lukstafi/deep-schema/issues/20#issuecomment-8232278129).
- **Whether to drop item construction.** That decision was to wait for 256 drawers. One reason
  for it is now gone: the learner does find its items in time there. The other half is
  open. If a trained cell reached the target at 256 as well, items would not be needed for
  that. If none did, the case for them would be stronger than at 64.
- **How a verdict changes with size.** The [verdicts at 16 and 64](#do-the-verdicts-change-on-fresh-streams)
  used the older step of the heads, and the learner with N/2 items did not yet remove
  copies. It failed at both sizes and holds here, but it is another learner. The three sizes
  are not one curve. On three development streams at 64 drawers, items at 2N took
  [four times](#why-do-accurate-items-miss-at-256-drawers) the handed items' time with centred heads.
- **Which limit is better.** The two learners differ in the copies they keep as well as in
  their limit.
- **Larger worlds.** The number of causes and the time to find each both grow with N. Nothing
  here says that found items stay within twice beyond 256.
- **How a faster search would do.** A [later study](#can-the-learner-search-for-several-items-at-once)
  has one that needs about half the pulls at this size, on three development streams.

### Can the learner search for several items at once?

**Yes, if a handle also watches while it waits. At 256 drawers the last cause then has its item
after 5.8 to 6.9 million pulls, where it took 22.8 to 24.4 million before.** The learner makes no
copies, misses no cause and gives no coin an item. It reaches the target in half the pulls. This
holds for the learner that removes copies, with at most N/2 items. With at most 2N items and
copies kept, the search is as fast but makes more copies at 64 drawers. This is exploratory, on
three development streams, and no verdict changes.

**Why the search is slow.** A handle without an item waits for one. It collects evidence over 512
of its own labels, and a test then asks whether its history tells more than the items there are.
A new item could explain what the handle just saw, so every new item empties the evidence of
[all waiting handles](#why-do-accurate-items-miss-at-256-drawers). But an item reads only the few
handles that it chose. What the others saw has nothing to do with it, so they could keep it.

There is a catch. A new item answers one half until it has watched 1,024 pulls of its handle and
picked the pulls that matter. We call that its look. Before its look nobody can read it, and nobody
knows which handles it will choose.

**Three forms**, each with one more change than the one before.

| Form | What it does |
|---|---|
| `chosen` | A new item empties nobody's evidence. After its look it empties that of the handles it chose |
| `waiting` | A handle also watches while it waits, and asks for an item only after its own look. So an item can be read as soon as it is made, and it empties the handles it chose at once |
| `window` | The step of a waiting handle's fits also starts again after every 512 labels |

**Protocol.** All three ran with centred heads on seeds 20031 to 20033, at both limits, at 16 and
64 drawers. The [rule](../runs/e2-search/settings.json) and the predictions were written down
before the runs. A form passes at a limit if at both sizes it

- leaves out no cause, gives no coin an item and removes no item wrongly,
- makes no more copies than the recorded learner on the same streams,
- has the last cause's item ready no later at 16 drawers, and in at most 0.9 times the pulls at 64,
- arrives on as many streams and no later, with errors at most 1.1 times as large.

Only what passed ran at 256 drawers, at twice the usual length. There it is compared with the first
half of the recorded runs.

**Result at 16 and 64 drawers.** Copies are [sums](../runs/e2-search/table.csv) over three streams.
Times are medians in pulls. Arrival is on the finer grid, where handed items arrive at 76,109 pulls
with 16 drawers and at 724,077 with 64.

| Drawers | At most | Learner | Copies made | Last cause ready | Arrival | [Verdict](../runs/e2-search/verdict.json) |
|---|---|---|---:|---:|---:|---|
| 16 | N/2, copies removed | Recorded | 27 | 103,694 | 128,000 | |
| 16 | N/2, copies removed | `chosen` | 28 | 85,946 | 128,000 | Too many copies |
| 16 | N/2, copies removed | `waiting` | 0 | 36,000 | 76,109 | Passes |
| 16 | N/2, copies removed | `window` | 0 | 35,000 | 76,109 | Passes |
| 16 | 2N, copies kept | Recorded | 44 | 102,349 | 152,219 | |
| 16 | 2N, copies kept | `chosen` | 54 | 67,188 | 107,635 | Too many copies |
| 16 | 2N, copies kept | `waiting` | 15 | 36,000 | 76,109 | Passes here |
| 16 | 2N, copies kept | `window` | 15 | 35,000 | 76,109 | Passes here |
| 64 | N/2, copies removed | Recorded | 22 | 1,373,007 | 1,722,156 | |
| 64 | N/2, copies removed | `chosen` | 147 | 593,317 | 1,024,000 | Too many copies |
| 64 | N/2, copies removed | `waiting` | 0 | 467,000 | 861,078 | Passes |
| 64 | N/2, copies removed | `window` | 0 | 466,000 | 861,078 | Passes |
| 64 | 2N, copies kept | Recorded | 55 | 1,912,648 | 2,435,496 | |
| 64 | 2N, copies kept | `chosen` | 216 | 703,647 | 1,217,748 | Too many copies |
| 64 | 2N, copies kept | `waiting` | 113 | 576,000 | 1,024,000 | Too many copies |
| 64 | 2N, copies kept | `window` | 111 | 466,000 | 861,078 | Too many copies |

No run leaves out a cause, gives a coin an item or removes an item wrongly.

- **Keeping evidence alone makes copies.** While a new item watches, the other handles of its cause
  go on and ask for items of their own. At 64 drawers the copies fill all 32 places. So here the wait
  after every new item was not wasted. It kept most copies away.
- **Watching while waiting ends that.** Such an item can be read from its first pull, so no copy
  comes before it. All copies that `waiting` and `window` make come later, once an
  item for the cause can already be read. With copies removed there are none.
- **With copies kept, late copies come.** A handle whose cause has an item may still find that its
  history tells a little more. It has more chances now that its evidence stays. If copies are
  removed, such a handle is not allowed to ask.

**Result at 256 drawers**, with at most N/2 items and copies removed. The first two rows come from
the [recorded runs](#why-do-accurate-items-miss-at-256-drawers). Ranges are over the
[three streams](../runs/e2-search/seeds.csv), in million pulls. Both errors are means at a check of the
doubling grid, the last that fits the usual length and the last that fits twice that. These stand at
16,384,000 and 32,768,000 pulls.

| Learner | Copies made | All conventions have an item | Last cause ready | Arrival, finer grid | Error, usual length | Error, twice that |
|---|---:|---:|---:|---:|---:|---:|
| Handed items | | | | 16.4 to 19.5 | 0.00627 | 0.00282 |
| Recorded | 32 | 8.0 to 16.1 | 22.8 to 24.4 | 27.6 | 0.02510 | 0.00258 |
| `waiting` | 0 | 0.52 to 0.53 | 6.5 to 6.9 | 13.8 | 0.00359 | 0.00136 |
| `window` | 0 | 0.52 to 0.53 | 5.8 to 6.9 | 13.8 | 0.00370 | 0.00141 |

- **It saves 16 to 19 million pulls of search and half the time to arrive.** The learner now arrives within
  the usual length, on all three streams.
- **It arrives before the handed items do.** Their heads learn from the first pull, while those items
  still answer one half. The learner's own heads start their step again with each new item, which may
  be why they are quicker in the end. We did not test that.
- **Restarting the step adds little.** `window` is ahead of `waiting` by 0.7 million pulls on one
  stream and by nothing on the other two. The small step of the waiting fits was
  [suspected](#why-do-accurate-items-miss-at-256-drawers) of holding the test back. It is not what
  holds it back here.

**The search still grows faster than the world.** With `waiting` the last cause is ready after
36,000, 467,000 and 6,583,000 pulls at 16, 64 and 256 drawers. That is 13 and 14 times as long
for four times the drawers. Before, it was 13 and 18 times. Conventions are no longer the problem.
At 256 drawers they all get their items as soon as the handles have looked. The items for sticking
drawers still come over 5 to 6 million pulls. A [later study](#what-does-a-waiting-handle-of-a-sticking-drawer-lack)
names the reason.

**What it costs.** Every handle now holds the counters of a watch from the start: 1,049,600 at 256
drawers, beside the 1,836,544 weights of the test. A pull took about as long as before.

**Was it foreseen?** [Mostly](../runs/e2-search/settings.json). `chosen` was expected to fail for
its copies, and the other two to pass at N/2 and fail at 2N with 64 drawers. At 256 the search came out faster
than predicted, 5.8 to 6.9 million pulls for `window` against 8 to 14. We expected `waiting` to be
later there or to miss some causes. It misses none and is hardly later.

**What this means for a new series at 16 and 64 drawers.**
[Such a series](https://github.com/lukstafi/deep-schema/issues/116) would ask again whether finding
and keeping hold there. Whether found items arrive within twice the handed items' time depends on
which search it takes. These are the ratios of the medians here, on the finer grid.

| Drawers | At most | Recorded | `waiting` | `window` |
|---|---|---:|---:|---:|
| 16 | N/2, copies removed | 1.68 | 1.00 | 1.00 |
| 64 | N/2, copies removed | 2.38 | 1.19 | 1.19 |
| 16 | 2N, copies kept | 2.00 | 1.00 | 1.00 |
| 64 | 2N, copies kept | 3.36 | 1.41 | 1.19 |

- **At most N/2.** `waiting` is the simpler of the two that pass, and `window` gains little on it. A
  series with the recorded search would mostly measure the wait for the last item.
- **At most 2N.** With copies kept no form passes, though all arrive sooner. With copies removed there
  is nothing left to try. The limit of N/2 never turned an item away in `waiting` or `window`, so
  a limit of 2N would give the same runs.
- **Keeping** compares handed items with the trained cells, so the search does not touch it.

Which learner a series should take is not decided here. A [later study](#does-the-learner-end-up-better-with-that-constant)
compares `waiting` with one more form and recommends `waiting`. The [recorded verdicts](#does-finding-hold-at-256-drawers)
belong to the older search and stand.

**What this does not say.**

- **A world that changes.** In these forms a handle looks once and picks its pulls for good. After a
  change those can be the wrong ones. The program refuses them there unless stale items go. A handle
  that [looks again and again](#does-the-faster-search-work-in-a-world-that-changes) mends this.
- **Causes that share pulls.** Here each handle belongs to one cause. Where causes overlap, an item
  can matter to handles that it did not choose.
- **How far three streams reach.** Their seeds were spent on earlier choices.

### What does a waiting handle of a sticking drawer lack?

**A constant input to its creation test. With one, the last sticking drawer at 256 has its item
after 0.80 to 1.08 million pulls, where it took 6.5 to 6.9 million.** The median handle then passes
as soon as it may ask, at 64 and at 256 drawers. This is an experiment about the cause, on three
development streams. It chooses no new learner, and no verdict changes.

**The suspect.** Before a handle gets an item, a small linear fit tries to explain what the handle's
head still misses. It reads the handle's last outcome and its *age*, the time since its own last
pull divided by N and at most 1. It also reads which handle was pulled just before, and averages of
the recent pulls and outcomes. These last two groups are 14 inputs for each drawer. The handle asks
for an item once the fit explains a tenth of the error. We call that part its *share*.

For a sticking drawer the age is what counts, since the drawer needs time to refill. But the head
has already learned the mean outcome. So a young handle needs a negative answer and an old one a
positive answer, and a weight on the age alone gives only one sign. The line needs an offset, and no
input of the fit is constant.

| Drawers | Best slope | Best offset | Best share with an offset | Without |
|---|---:|---:|---:|---:|
| 64 | 0.577 | -0.455 | 0.134 | 0.033 |
| 256 | 0.577 | -0.455 | 0.136 | 0.034 |

This is a [calculation](../runs/e2-wait/limits.csv) for a fit on the last outcome and the age. The
test wants 0.1. The fit can still put an offset together, because exactly one handle was pulled just
before. If all 2N weights of that group are equal, they act as a constant, and the averages work in
the same way. But each label touches only a few of these weights. So with more drawers it should take
more labels.

**Protocol.** Take the learner `waiting` of the
[study above](#can-the-learner-search-for-several-items-at-once) with at most N/2 items, on seeds
20031 to 20033 at 64 and 256 drawers. Change only what the fit reads, for all handles alike.

| Arm | The fit reads | It asks |
|---|---|---|
| `waiting` | What it always read | How does the share grow? |
| `constant` | The same and a constant | Is the constant what is missing? |
| `sign` | The same and an input that is 1 or -1, by the side of the pull just before | Would any one more input do? |
| `own` | The last outcome and the age only | Do the other inputs only get in the way? |
| `own-constant` | The last outcome, the age and a constant | Are the others needed for more than the offset? |

The [rule and the predictions](../runs/e2-wait/settings.json) were written down before the runs.
`waiting` repeats its record item by item.

**Result.** Times are ranges over the three [streams](../runs/e2-wait/seeds.csv), in million pulls. A
*wait* is the number of labels that a handle had when it got the first item of its drawer. The table
gives the median over the drawers of a stream, and then the range over the streams.

| Drawers | Arm | Sticking drawers with an item | Last of them | Median wait in labels |
|---|---|---:|---:|---:|
| 64 | `waiting` | 48 of 48 | 0.39 to 0.58 | 2,122.5 to 2,268 |
| 64 | `constant` | 48 of 48 | 0.21 to 0.23 | 1,027.5 to 1,031 |
| 64 | `sign` | 48 of 48 | 0.55 to 0.65 | 2,842.5 to 3,893 |
| 64 | `own` | 0 of 48 | | |
| 64 | `own-constant` | 48 of 48 | 0.23 to 0.28 | 1,027.5 to 1,034.5 |
| 256 | `waiting` | 192 of 192 | 6.52 to 6.88 | 6,161.5 to 7,005.5 |
| 256 | `constant` | 192 of 192 | 0.80 to 1.08 | 1,026 to 1,028.5 |
| 256 | `sign` | 179 of 192 | Not within 7.3 | 9,367.5 to 9,870.5 |
| 256 | `own` | 5 of 192 | Not within 7.3 | |
| 256 | `own-constant` | 192 of 192 | 0.93 to 1.17 | 1,026 to 1,028 |

All [four conditions](../runs/e2-wait/verdict.json) of the rule hold. No arm makes a copy, gives a
coin an item or misses a convention.

- **The constant shortens the search 2.1 times at 64 drawers and 7.4 times at 256.** So it removes
  most of what grew with the number of drawers. From 64 to 256 drawers the median last item now
  takes 3.7 times as long, for four times the drawers. Before, it was 14 times.
- **One more input is not enough.** `sign` lengthens the input as much as the constant does, and it is
  later on two of three streams at 64 and on all three at 256. It cannot serve as an offset.
- **The many inputs are not a burden to be rid of.** We had suspected them, because their number
  grows with N and they say almost nothing about the drawer. Without them and without a constant,
  the test finds next to no sticking drawer. They were the only way to an offset.
- **With a constant they are hardly needed here.** `own-constant` has three weights for each handle
  and comes close to `constant`, which has 3,587 at 256 drawers.

**The offset over time.** These are [means](../runs/e2-wait/shares.csv) over the handles that still wait
at that label. Those that got an item are gone, so later rows are about the slow ones.

| Drawers | Arm | Labels | Handles waiting | Share | Weight of the age | Offset |
|---|---|---:|---:|---:|---:|---:|
| 64 | `waiting` | 1,024 | 96 of 96 | 0.045 | 0.198 | -0.043 |
| 64 | `waiting` | 2,048 | 54 of 96 | 0.059 | 0.260 | -0.092 |
| 64 | `constant` | 1,024 | 75 of 96 | 0.095 | 0.429 | -0.282 |
| 256 | `waiting` | 1,024 | 384 of 384 | 0.034 | 0.176 | -0.012 |
| 256 | `waiting` | 4,096 | 309 of 384 | 0.043 | 0.229 | -0.053 |
| 256 | `waiting` | 8,192 | 113 of 384 | 0.054 | 0.275 | -0.103 |
| 256 | `constant` | 1,024 | 292 of 384 | 0.093 | 0.436 | -0.284 |

After 1,024 labels the offset at 256 drawers is less than a third of that at 64. It reaches
-0.04 there after three times as many labels. With a constant it is the same at both sizes.

**The margin stays thin.** Even with a constant the mean share at 1,024 labels is just below 0.1, and
the best line reaches only 0.13 to 0.14. A share is measured over 512 labels, so it goes up and down by
chance, and a handle gets its item when it happens to be above 0.1. That is why some handles still
wait for up to 2,103 labels at 256 drawers. The time of the last pull of the *other* handle would tell
more, but the test sees that only for some ten pulls. No arm here tests how much it would help.

**What this does not say.**

- **That a learner should have the constant.** No run here goes on to the usual length at 256. A
  [later study](#does-the-learner-end-up-better-with-that-constant) did, and there the learner is no better.
- **Other worlds or limits.** Copies were removed and the world did not change. With at most 2N items
  and copies kept, a quicker test may make more copies.

### Does the learner end up better with that constant?

**No. At 256 drawers it then has all its items after 0.80 to 1.17 million pulls, where it took 6.5 to
6.9 million, but it reaches the target later.** It arrives after 16.4 million pulls instead of 13.8,
and its error at that point is 1.6 to 1.7 times as large. So the learner stays without a constant.
This is exploratory, on three development streams, and no verdict changes.

**Protocol.** The learner is `waiting` of the
[search study](#can-the-learner-search-for-several-items-at-once), with at most N/2 items and copies
removed. It ran with the inputs `constant` and with `own-constant` of the
[study above](#what-does-a-waiting-handle-of-a-sticking-drawer-lack), on seeds 20031 to 20033 at 16,
64 and 256 drawers, for the usual 65,536 pulls per drawer. The
[rule and the predictions](../runs/e2-constant/settings.json) were written down before these runs. A
form passes if at all three sizes it

- leaves out no cause, gives no coin an item, removes no item wrongly and makes no more copies,
- arrives on as many streams and no later, and at 256 drawers sooner,
- has errors at most 1.1 times as large.

**Result.** Times are [medians](../runs/e2-constant/seeds.csv) in pulls, with arrival on the finer grid.
Both errors are ratios to `waiting` on the same streams, as geometric means. At 256 drawers the final
error is the one after 16,384,000 pulls, the last check that fits. The recorded run there was twice as
long, so it has no second half to compare.

| Drawers | Learner | Last cause ready | Arrival | Final error | Second half | [Verdict](../runs/e2-constant/verdict.json) |
|---|---|---:|---:|---:|---:|---|
| 16 | `waiting` | 36,000 | 76,109 | | | |
| 16 | `constant` | 34,000 | 76,109 | 1.03 | 1.01 | Passes |
| 16 | `own-constant` | 62,000 | 90,510 | 1.01 | 1.01 | Later |
| 64 | `waiting` | 467,000 | 861,078 | | | |
| 64 | `constant` | 228,000 | 724,077 | 1.04 | 0.96 | Passes |
| 64 | `own-constant` | 234,000 | 724,077 | 1.01 | 0.96 | Passes |
| 256 | `waiting` | 6,583,000 | 13,777,247 | | | |
| 256 | `constant` | 840,000 | 16,384,000 | 1.67 | | Later, larger error |
| 256 | `own-constant` | 1,141,000 | 16,384,000 | 1.63 | | Later, larger error |

All 18 runs arrive, and the three streams of an arm all arrive at the same check. No run makes a copy,
leaves out a cause or gives a coin an item.

**Where the time goes.** These are [mean errors](../runs/e2-constant/curves.csv) at 256 drawers after so
many million pulls, over all handles and then over one kind.

| Learner | 2.4 | 4.1 | 8.2 | 11.6 | 16.4 | Conventions, 16.4 | Sticking, 16.4 | Rates, 16.4 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Handed items | 0.0804 | 0.0337 | 0.0153 | 0.0098 | 0.0063 | 0.0020 | 0.0203 | 279 |
| `constant` | 0.0727 | 0.0309 | 0.0154 | 0.0095 | 0.0060 | 0.0025 | 0.0180 | 405 |
| `own-constant` | 0.0706 | 0.0306 | 0.0151 | 0.0094 | 0.0058 | 0.0024 | 0.0174 | 432 |
| `waiting` | 0.0569 | 0.0343 | 0.0164 | 0.0073 | 0.0036 | 0.0015 | 0.0101 | 822 |

From 2.4 million pulls onward the lead changes twice. With a constant the learner is first behind,
although it already has all its items. At 2.4 million pulls its error on conventions is 0.094 to 0.099, against 0.061 in `waiting`. It is
ahead on the checks from 3.4 to 8.2 million, while `waiting` still lacks items for sticking drawers or has just
got them. From 9.7 million on it is behind for good. So the time does not go into the search any more. It
goes into the heads, which still have to learn to read the items.

- **Early items leave the heads with a small learning rate.** A head's
  [rate](#how-should-the-heads-learn-when-an-item-comes-late) starts at 0.1 and has halved after 1,000 labels,
  about 512,000 pulls at 256 drawers. The rate of every head starts again whenever an item arrives. In
  `waiting` items come until 6.9 million pulls, at 85 to 87 different times, so the rates stay large. With
  a constant the last item comes by 1.2 million, and from then on they only shrink.
- **The last column adds these rates up**, from the time a sticking drawer's item can be read. It is an
  estimate from the times of the items and the average number of labels. `waiting` has about twice the
  sum of the learners with a constant, although its items come later. The larger the sum, the smaller the
  error on sticking drawers.
- **That is the schedule, not the step itself.** A head divides its rate by the squared length of its
  [centred input](#why-do-accurate-items-miss-at-256-drawers), which also changes as items come and learn. No
  record has that length. So the steps that were taken need not differ twofold.
- **Conventions show the same, although their items come at the same time.** Each convention gets its
  item at the same pull in all three learners, and in 94 of 96 cases at the same handle. Still their
  error ends 1.6 times as large with a constant.
- **The handed items show it too.** They are there from the start, and at 256 drawers they do no better
  than the learner with a constant. So items that come sooner cannot help much more here.

This fits all the figures, but it is not an experiment. No run here changes the learning rate alone. A
[later study](#how-should-the-heads-keep-learning-when-the-items-come-early) does, and it is the cause.

**The leaner form is later at 16 drawers.** With only the last outcome, the age and the constant, the
last sticking drawer there gets its item after 55,000 to 65,000 pulls instead of 34,000 to 36,000. So
the many other inputs do help in the smallest world. We had not expected that.

**Was it foreseen?** The rest was. The handed items had already come in later than `waiting` at 256
drawers. So we expected the forms to pass at 16 and 64 and to fail at 256, with arrival at 16,384,000
pulls and an error 1.3 to 1.8 times as large.

**Which learner a new series should use.** For
[the series](https://github.com/lukstafi/deep-schema/issues/116) at 16 and 64 drawers we recommend
`waiting`, without a constant. At those two sizes alone `constant` would pass, and at 64 it arrives as
soon as handed items do. But one learner is wanted for all sizes, and that one falls behind at 256. With
[another step for its heads](#how-should-the-heads-keep-learning-when-the-items-come-early) it no longer does.

**What this does not say.**

- **That a fast search is useless.** It may pay once the heads keep learning without new items. That was
  [tried next](#how-should-the-heads-keep-learning-when-the-items-come-early), and it does.
- **Longer runs, a world that changes, or at most 2N items.** None of these ran.
- **How far three streams reach.** Their seeds were spent on earlier choices.

### How should the heads keep learning when the items come early?

**With a step that shrinks at a pace of its own, whatever the length of the input.** With a constant
in its creation test the learner has all its items early, and it was still behind at 256 drawers. The step of
its heads was the reason: it was small before they had learned to read the items. With the new step the
learner reaches the target after 9.7 million pulls instead of 13.8, and its error after 16.4 million is
0.56 times as large. At 16 and 64 drawers it ends no worse. This is exploratory, on three development
streams, and no verdict changes.

**First, the step alone.** Take the learner `own-constant` of the
[study above](#does-the-learner-end-up-better-with-that-constant) at 256 drawers. Its last item comes after
0.9 to 1.2 million pulls. In `waiting`, the learner without a constant, items come until 6.5 to 6.9 million,
and every head starts its step again each time. Now let the heads of `own-constant` start again at those pulls
too. Nothing else differs, and all its items, their errors and their times are the same to the last digit. This
is an experiment and not a learner, since it copies the times from another run.

The [rule](../runs/e2-shrink/settings.json) was fixed before the runs. Divide the error after 16,384,000
pulls by that of `waiting` on the same stream, and take the geometric mean over the streams. At most 1.1
means that the explanation holds. Up to 1.28 the step would be at least half of the cause, and above that
a small part or none.

| Learner, 256 drawers | Figure | Arrival, finer grid | Conventions | Sticking | Coins | Overall |
|---|---:|---:|---:|---:|---:|---:|
| `waiting` | 1 | 13,777,247 | 0.0015 | 0.0101 | 0.0012 | 0.0036 |
| `own-constant` | 1.63 | 16,384,000 | 0.0024 | 0.0174 | 0.0011 | 0.0058 |
| `own-constant`, starts added | **0.49** | 9,741,985 | 0.0016 | 0.0025 | 0.0013 | 0.0017 |

**So the explanation [holds](../runs/e2-shrink/verdict.json).** The added starts are enough to close the gap,
and they do more. The heads now have early items and a large step for as long as in `waiting`. The sum of their
[rates](../runs/e2-shrink/curves.csv) since a sticking drawer's item could be read is about 1,310, against 820
in `waiting` and 430 without the added starts. We had expected a figure between 0.5 and 0.9.

**Then, two rules that a learner can follow.** They copy nothing and do not read the layout. n is the number of
labels that a head has had since its last start, and S the squared length of its
[centred input](#why-do-accurate-items-miss-at-256-drawers).

| Rule | The step |
|---|---|
| Today | 0.1/(S(1 + n/1,000)) |
| `hold` | The full 0.1/S for the first 50 labels for each item there is, and from there as today |
| `length` | 0.1/(S + n/250) |

A step that simply shrinks more slowly for every head could not pass. At 16 drawers most of the final error
is noise, and that follows the size of the step at the end. So a rule has to add its learning early, or only
where the input is long. `hold` does the first. It lasts 300 labels with 6 items and 4,800 with 96. `length`
does the second. Its step halves after 250 × S labels, so it shrinks more slowly than today where S is above 4
and faster where it is below. In the long run it is 25/n at every size.

**The numbers 50 and 250** come from a [trial](../runs/e2-shrink/trial.csv) with handed items whose heads
start again when an item has looked. It also ran 100 and 350. How to choose was fixed before. With 100 the
median arrival at 16 drawers was one check later than without a rule. With 350 the error over the second half
at 64 was 1.104 times as large, where 1.1 was allowed. So both rules have some room at 256 drawers and little at
the smaller sizes.

**Protocol.** Both rules ran with the learner `constant` at all three sizes, for the usual 65,536 pulls per
drawer. They had to pass the rule of the study above against `waiting`, and the
[numbers and the predictions](../runs/e2-shrink/rules.json) were written down first. All 18 runs have the same
items at the same times as without a rule.

**Result.** Arrival is the [median](../runs/e2-shrink/seeds.csv) in pulls on the finer grid. The errors are
ratios to `waiting`, as geometric means. At 256 drawers the final error is the one after 16,384,000 pulls.

| Drawers | Learner | Arrival | Final error | Second half | [Verdict](../runs/e2-shrink/verdict.json) |
|---|---|---:|---:|---:|---|
| 16 | `waiting` | 76,109 | | | |
| 16 | `constant` | 76,109 | 1.03 | 1.01 | |
| 16 | `constant`, `hold` | 76,109 | 1.04 | 1.01 | Passes |
| 16 | `constant`, `length` | 76,109 | 0.86 | 0.85 | Passes |
| 64 | `waiting` | 861,078 | | | |
| 64 | `constant` | 724,077 | 1.04 | 0.96 | |
| 64 | `constant`, `hold` | 724,077 | 1.05 | 0.98 | Passes |
| 64 | `constant`, `length` | 724,077 | 1.04 | 0.96 | Passes |
| 256 | `waiting` | 13,777,247 | | | |
| 256 | `constant` | 16,384,000 | 1.67 | | Failed before |
| 256 | `constant`, `hold` | 11,585,238 | 0.93 | | Passes |
| 256 | `constant`, `length` | 9,741,985 | 0.56 | | **Passes, and wins** |

Both rules pass. The errors count as geometric means, and on a single stream the ratio for `hold` is up to 1.104.
For each rule and size all three streams arrive at the same check. No run makes a copy, leaves out a cause or
gives a coin an item. The rule said beforehand that the sooner arrival at 256 drawers decides between them, and
that is `length`.

| Learner, 256 drawers | 4.1 | 8.2 | 11.6 | 16.4 | Conventions, 16.4 | Sticking, 16.4 | Coins, 16.4 |
|---|---:|---:|---:|---:|---:|---:|---:|
| `waiting` | 0.0343 | 0.0164 | 0.0073 | 0.0036 | 0.0015 | 0.0101 | 0.0012 |
| `constant` | 0.0309 | 0.0154 | 0.0095 | 0.0060 | 0.0025 | 0.0180 | 0.0011 |
| `constant`, `hold` | 0.0300 | 0.0105 | 0.0058 | 0.0034 | 0.0020 | 0.0084 | 0.0011 |
| `constant`, `length` | 0.0295 | 0.0088 | 0.0039 | 0.0020 | 0.0016 | 0.0033 | 0.0015 |

These are mean errors after so many million pulls. The gain is on the sticking drawers. Coins pay a little for
`length`, because its step is larger at the end.

**Was it foreseen?** Yes, for the two rules: `length` at 9,741,985 pulls with an error of 0.5 to 0.7, and `hold`
close to the limit at 256. The trial had shown it. For the step alone the figure came out just below the range.

**What this means next.**

- **The early items now pay.** One learner is wanted for all sizes, and on these streams `constant` with `length`
  is the best of them at 256 drawers and no worse at 16 and 64.
- **For [the series](https://github.com/lukstafi/deep-schema/issues/116) at 16 and 64 drawers.** We recommended
  `waiting` before. This learner is now a candidate too. Which one it takes is not decided here.
- **For handed items.** They gain as well. In the trial at 256 drawers they arrive at 9,741,985 pulls with
  `length`, and without it on two of three streams at 16,384,000. If a series takes the new step, both
  sides of the comparison with handed items have to have it.
- **For a world that changes.** Nothing ran there. `length` lets the step shrink more slowly where the input is long,
  and nothing here says how that works after a change.

**What this does not say.**

- **That the actual steps are known.** No record has the length of the input. The first part changes the schedule
  of the step and not the input, since the items are the same.
- **That 250 is the best number.** Four settings were tried, all on the streams that then judged the rules.
- **Fresh streams, longer runs or the trained cells.** None of these ran.

### Q3 · A change of structure

Partway through a stream the workshop's hidden structure changes. Does what
a learner built before then help it recover, or hold it back?

**Items that no longer fit hold it back, so they have to go.** A learner that
keeps all its items recovers, but later than one that starts from nothing. Delete
its items at the change and the delay is gone. By the rule below, garbage
collection comes first at both sizes. A learner that keeps testing its items and
drops those that fail is not slower than a fresh start, and nobody has to tell
it of the change. [The results](#what-came-out-when-the-world-changed) are at
the end.

The protocol, the arms and the rule were fixed before the first stream that
counts. The [records](../runs/README.md#a-change-of-structure) name the commit.

**What changes.** Three things change at once, between two pulls. The
convention drawers are dealt at random into new groups of four. Their marks
are drawn again, with two of each in a group. And half of the sticking
drawers, N/8 of them, change places with as many coins. If a new group turns
out to have the same four drawers as an old one, all groups are dealt again.
Each stream has its own change. By chance a drawer keeps some of its three
old group mates, 1.2 on average at 16 drawers and 0.3 at 64.

**What the filter believes at that moment.** The exact filter knows when the
change comes and what the new structure is.

- A new group's bit is drawn afresh with even odds, so the belief is one half.
- A drawer that starts to stick is armed, so the belief is 1.
- A sticking drawer that stays keeps its state, and the filter its belief.

So a cause that the change makes begins as every cause does at the start of
a stream. The [module](../lib/workshop_change.ml) that makes the change
promises this, and a test holds the filter against a count of all hidden
states, written drawer by drawer from the text of this page.

**The target stays the same number.** It is 5% of the error of an answer
that uses no history, and the drawers of each kind are as many as before. A
test works it out again for a changed layout and gets the same fraction. It
is a long-run figure. Just after the change the beliefs are unusual, because
every new group is at one half and every new sticking drawer at 1.

**How long.** The change comes at the end of the usual stream, after
65,536 × N pulls. The stream then goes on for twice as long. A shorter second
part would cut the answer off. Without any change, a learner with at most N/2
items [needs up to 4,096,000 pulls](../runs/e2-fresh/seeds.csv) at 64
drawers, and the usual stream has 4,194,304. A learner only a little slower
after the change would then look as if it never recovered.

**Arms.** All are the learners of the
[fresh series](#do-the-verdicts-change-on-fresh-streams), with the same steps.
Every arm of a stream sees the same pulls and is scored against the same
filter. No learner is told of the change unless the table says so. The
[settings](../runs/e2-change/settings.json) hold each command.

| Source | Drawers | It goes on with everything | Its fresh start |
|---|---|---|---|
| Found items, at most 2N | 16, 64 | All items stay. Two more arms remove items, [see below](#removing-items-in-a-world-that-changes) | A new learner starts at the change |
| Found items without copies | 16 | The same with [the rule that removes copies](#can-a-learner-manage-with-n2-items). One more arm removes stale items | A new learner with that rule |
| Handed items | 16, 64 | All items stay. Each new cause is handed one more, on its first handle that has none | A new learner is handed one item for each cause there is now |
| Trace cell, GRU | 16 | Weights, state and heads stay | A new cell with new heads |
| Exact beliefs | 16, 64 | The heads stay | New heads |

- **Handed items are told of the change.** The new ones arrive at that moment.
  Items that arrive make every head's step
  [start again](#how-should-the-heads-learn-when-an-item-comes-late), so that
  happens here too. This arm shows what stale items cost a learner that need
  not search for new ones.
- **The cells run at 16 drawers only.** At 64 neither reaches the target, so
  there is nothing to recover.
- **A control: steps start again.** A learner's step shrinks as it learns. By
  the change it is a thirty-fourth of what it was, for the cells and for
  heads that no new item restarts. A cell that goes on may then be slow
  because of its step and not because of what it knows. In this control the
  weights stay and only the steps start again. It runs for the cells and for
  exact beliefs and decides nothing.

**Seeds.** Seeds 20031 to 20033 are for the trial and for choosing. The
series uses **20241 to 20270** at both sizes.

#### Removing items in a world that changes

An item that has looked chose the pulls that matter to it, once. If its cause
changes, it goes on answering by its old pulls. It is *stale*.

**Two arms remove items from the judged learner.**

- **Deleted.** Every item goes at the change, those still watching too. This
  arm is told when the change comes. It shows what the learner is worth
  without its items. It is not a fresh start, since the heads and the creation
  tests keep what they learned.
- **Weeded.** An item goes on looking. Each next 1,024 pulls of its handle
  are a look of their own, with the test of the first look. If a pull that the
  item chose no longer passes, the item goes. This holds from the start of the
  stream, and nobody tells the learner of the change. A pull that passes for
  the first time changes nothing. The rule adds no number of its own.

**What happens when an item goes.** Its weight moves into the bias at one half,
in every head and in every creation test that waits. One half is what an item
answers before it knows anything. Say a head answers 0.1 plus 0.8 times an
item. Without the item it answers 0.1 + 0.8 × 0.5 = 0.5. The item's last value
would not do. It can be close to 0 or 1 by chance, and would then stay in the
head's answer. The item's handle gets a new creation test. Nothing else starts
again: no step, and no evidence of another handle. So the deleted arm differs
from the one that keeps its items in those items alone.

**Why 1,024 pulls.** We [counted](../runs/e2-change/looks.csv) on seeds 20031 to
20033, without a learner, for every handle that has a cause. In 34,021 looks of
1,024 pulls at a cause that did not change, no pull that matters failed the
test. In 68,588 looks of 512 pulls, 586 looks lost one. A look that was under way
at the change is in neither number. After the change every handle whose cause had
changed lost a pull by its second look at the latest, with either length. The
look under way at the change is the first of these.

**It also corrects a wrong choice.** A first look now and then chooses a pull
too many by chance. The next look most likely finds nothing there, and the
item goes although its cause is the same. Its handle can then ask for
another. The tables count such items apart from the stale ones.

**What the rule assumes.** A pull belongs to one cause, as for
[copies](#can-a-learner-manage-with-n2-items). It notices a cause that lost a
pull. It does not notice one that only gained pulls, or that keeps its pulls
and behaves differently. Neither happens here, because no old group stays
whole.

**Which learner is judged.** The one that may keep 2N items and does not
remove copies. With the rule that removes copies, an item speaks for the pulls
it chose, and a handle that is spoken for gets no other item. A stale item goes
on speaking. So the handles that need a new item most may not ask for one, and
a learner that keeps all its items could hardly recover. The question would be
settled by that rule and not by what stale items cost. That learner is a source
of its own here, beside its own fresh start, and does not decide about garbage
collection. In the series it runs at 16 drawers only. At 64 it would take
another 5 core-hours, so there it has the three streams of the trial. With centred heads it later
[ran on 30](#does-the-smallest-learner-recover-at-64-drawers).

#### The rule for Q3

**Recovered.** Checks come 1,000 × 2^(j/4) pulls after the change, each over
the next 10,000 pulls. A stream recovers at the first check from which the
error stays below the target at every later one. This is how
[Q1](#what-to-report) defines arriving, on its finer grid and with the clock
started at the change. A run that fails counts as a miss.

1. **Is there anything to recover?** Judge a source at a size only if it had
   reached the target before the change on more than 15 of the 30 streams.
2. **Does it recover?** Yes on more than 15 streams, no if more than 15 miss.
   At exactly 15 there is no verdict.
3. **Is it slower than its own fresh start?** Compare the two on each stream. A
   miss is later than any recovery. Two misses are a tie, and so is the same
   check. A tie counts for neither side.
   - It is **slower** if the streams where it is later outnumber those where
     it is earlier by at least 12.
   - It is **faster** if it is the other way round.
   - Otherwise there is **no clear difference** if both recover on more than
     15 streams, and **no verdict** if not.

**Why 12.** Suppose the two were equally fast. Then one side would still lead
by 12 or more in at most 4.3% of such series, however many streams tie. If a
bare majority were enough, one side would win in up to 86% of them.

**What comes from Q1, and what does not.** The
[maintainer's rule](https://github.com/lukstafi/deep-schema/issues/20#issuecomment-8119139971)
gives the lasting arrival, the target, "most" as more than half of the
streams, and a verdict for each size by itself. Two things differ, because
the question does. Q1 asks whether two different sources are comparable, so
it allows a factor of two on the doubling grid. Q3 asks whether one source
pays for its past on the same stream. A factor of two would hide most of that
price, and a grid that doubles would show it or not depending on where the
checks happen to fall. Medians over the streams that arrive are not the test
either, since they leave out the misses. They are reported, with the doubling
grid beside the finer one.

**What this rule cannot see.** Neighbouring checks are 19% apart. No clear
difference does not mean that there is no price.

**What each result would mean.** [Q3 in the plan](../RESEARCH.md#what-cannot-be-derived)
says that items need garbage collection before anything else if stale items
cost more than relearning from nothing. The found items decide this, at each
size.

| Going on with all items, against the fresh start | Against deleting every item | What follows |
|---|---|---|
| Slower | Slower | Stale items cost more than relearning. **Garbage collection comes first** |
| Slower | Anything else | The learner pays for its past, but the items are not shown to be the reason. Look at the heads and the creation test next |
| No clear difference | Anything | Garbage collection need not come first |
| Faster | Anything | What was built before helps |
| No verdict, or nothing to recover | Anything | Undecided at this size |

If the first row holds at one size, garbage collection comes first, and the
report names the size. A rule that removes items is enough if its arm recovers
and is not slower than the fresh start of its source. The other sources cannot settle this.
They show whether a price for the past belongs to items alone. Their times
stand beside those of the items, and that comparison gives no verdict.

**What to report.** For each arm give the streams that had arrived before the
change, those that recover and those that do both, the median time on both
grids, and how many streams are later, tied and earlier than the fresh start.
For the streams that miss, give the error left at the end for five kinds of
drawer: conventions, sticking drawers that stayed, new sticking drawers, coins
that stayed and new coins.

#### What came out when the world changed

All 810 runs finished, on 30 fresh streams a size. The table gives the streams
that recover and their median time after the change, on the grid that decides.
The next column counts the streams on which the arm is later than its own fresh
start, tied with it and earlier. [All arms](../runs/e2-change/table.csv),
[pairs](../runs/e2-change/pairs.csv) and [verdicts](../runs/e2-change/verdict.json)
are recorded.

| Drawers | Found items, at most 2N | Recover | Median pulls | Later, tied, earlier | Against the fresh start |
|---|---|---:|---:|---|---|
| 16 | Fresh start | 30/30 | 181,019 | — | — |
| 16 | All items kept | 30/30 | 362,039 | 30, 0, 0 | Slower |
| 16 | All items deleted | 30/30 | 181,019 | 10, 16, 4 | No clear difference |
| 16 | Weeded | 30/30 | 181,019 | 14, 10, 6 | No clear difference |
| 64 | Fresh start | 30/30 | 2,435,496 | — | — |
| 64 | All items kept | 29/30 | 2,896,309 | 23, 7, 0 | Slower |
| 64 | All items deleted | 30/30 | 2,435,496 | 7, 14, 9 | No clear difference |
| 64 | Weeded | 30/30 | 2,048,000 | 1, 10, 19 | Faster |

**Garbage collection comes first, at both sizes.** The learner that keeps its
items is slower than its fresh start. It is also slower than the arm that deletes
them, on all 30 streams at 16 drawers and on 26 at 64, and never earlier. The two
differ in those items alone. The cost is a factor of 2 in median time at 16
drawers and of 1.2 at 64. On the doubling grid the medians are 512,000 against
256,000 at 16, and equal at 64.

**The rule that weeds is enough, at both sizes.** At 64 drawers it also beats
deletion, on 19 streams against 1. The weeded learner keeps the items whose cause
is still there, and those help. The gain is one check of the finer grid, 16% of
the time.

**What it dropped.** After the change 1,305 stale items went and none was left.
The last one went after a median of 47,309 pulls at 16 drawers and 190,886 at
64. Over the whole streams twelve other items went by their own look, and all of
them had chosen a wrong pull. No item with the right pulls was dropped.

**Why stale items cost.** They hide what is missing. A stale item still says
something about its old drawers, and the creation test sees only the error that is
left. At 16 drawers one new group never got an item of its own on 27 of 30
streams. At 64 the last new group got its first item after a median of 2.02
million pulls. That is over all 30 streams, with the 12 on which some group never
did counted as later than any other. In the fresh and deleted arms that median is
0.72 and 0.71 million, and no group was left out. These counts and times are
[worked out](../runs/e2-change/groups.csv) from the admissions of items in the records. At the end the
kept items' error is 0.0061 on convention drawers at 16 drawers and 0.0057 at
64. The fresh start has 0.0003 and 0.0005.

**The other sources do not decide this. They show where else the past costs.**

| Drawers | Source | It goes on | Its fresh start | Steps start again |
|---|---|---|---|---|
| 16 | Exact beliefs | 30/30, 608,874 | 30/30, 26,909 | 30/30, 29,454 |
| 16 | Handed items | 30/30, 181,019 | 30/30, 107,635 | — |
| 16 | Found items without copies | 6/30, 1,469,952 | 30/30, 152,219 | — |
| 16 | The same, weeded | 30/30, 181,019 | 30/30, 152,219 | — |
| 16 | Trace cell | 0/30, — | 30/30, 181,019 | 6/30, 1,024,000 |
| 16 | GRU | 0/30, — | 25/30, 608,874 | 12/30, 1,217,748 |
| 64 | Exact beliefs | 0/30, — | 30/30, 362,039 | 30/30, 430,539 |
| 64 | Handed items | 30/30, 4,096,000 | 30/30, 1,448,155 | — |

- **Every source that goes on unchanged is slower than its fresh start.** Before
  the change the GRU had arrived on 22 streams and every other source on all 30.
- **A small step is one cost.** Exact beliefs are right from the first pull after
  the change, so only the heads have to learn. With the steps they had left they
  miss at 64 drawers on all 30 streams. If the steps start again, they recover on
  all.
- **For the cells the step is not the only cost.** With steps that start again
  most streams still miss. Their steps are then those of a new cell, so what they
  kept holds them back.
- **Removing copies without removing stale items is the worst for found items.** A
  stale item goes on speaking for the handles it chose. Two of the four new
  causes got no item on any stream. Weeding repairs that, with no clear difference
  from the fresh start. At 64 drawers this learner has only the three streams of
  the [trial](../runs/e2-change/trial-table.csv), which agree.

**The error left on streams that miss.** Each figure is a mean over those
streams, over the last 10,000 pulls. The target is about 0.0063 at 16 drawers and
0.0064 at 64. A stream can end below it and still miss, if its last check was
above.

| Drawers | Arm | Streams that miss | All | Conventions | Sticking, stayed | Sticking, new | Coin, stayed | Coin, new |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 16 | Found without copies, kept | 24 | 0.0339 | 0.0670 | 0.0008 | 0.0011 | 0.0002 | 0.0008 |
| 16 | Trace cell, kept | 30 | 0.0199 | 0.0192 | 0.0055 | 0.0763 | 0.0001 | 0.0008 |
| 16 | Trace cell, steps again | 24 | 0.0102 | 0.0016 | 0.0022 | 0.0724 | 0.0002 | 0.0003 |
| 16 | GRU, kept | 30 | 0.0165 | 0.0104 | 0.0117 | 0.0770 | 0.0001 | 0.0016 |
| 16 | GRU, fresh | 5 | 0.0104 | 0.0016 | 0.0405 | 0.0355 | 0.0002 | 0.0002 |
| 16 | GRU, steps again | 18 | 0.0093 | 0.0023 | 0.0018 | 0.0624 | 0.0002 | 0.0003 |
| 64 | Exact beliefs, kept | 30 | 0.0071 | 0.0070 | 0.0013 | 0.0157 | 0.0002 | 0.0120 |
| 64 | Found items, kept | 1 | 0.0063 | 0.0090 | 0.0026 | 0.0036 | 0.0030 | 0.0052 |

Found items miss the new groups. A cell whose steps start again mostly misses
the drawers that began to stick. The trace cell that just goes on loses as much
in all on conventions, since those are four times as many drawers.

**What this means for a learner that goes on.** In a world that changes, what it
built is worth keeping only if it goes on asking whether each piece still holds.
Here the test that made an item was enough to retire it.

**What this does not show.** There was one change, at one moment, and no old
group stayed whole. The rule notices a cause that loses a pull, and no other kind
of change was tried. The length of a look was counted on this workshop. The heads
are those of the fresh series. Centred heads across a change come next.

#### Do centred heads and the removal of stale items work together?

**Yes at 64 drawers, with either learner. At 16 the pair recovers as well, but there it
passes our test with one learner and just misses it with the other.** With both settings a
learner recovers on every stream and no later than with either one alone. This is
exploratory, on seeds 20031 to 20033, and gives no verdict on the workshop.

**The question.** [Centred heads](#why-do-accurate-items-miss-at-256-drawers) learn on each
input less its running mean. [Weeding](#removing-items-in-a-world-that-changes) drops an item
when a pull it relies on stops working. Each helped where it was tried. Two things could go
wrong between them. The weight of an item that goes moves into the bias at one half, while a
centred head has a mean of its own for that item. And the means do not start again when the
world changes.

**Protocol.** The [rule and the expectations](../runs/e2-pair/settings.json) were written down
before the runs. The changed world is that of Q3. The ordinary one is the usual stream, which is
the part before the change. A third stream has no change and is as long as the changed one in
all. The pair *works together* if three things hold.

- It recovers on all three streams.
- In each world it is no worse than either setting alone. Its median time is no later on either
  grid, and its final and second-half errors are at most 1.1 times as large. These are
  geometric means of the ratios on each stream.
- It recovers at most one check of the finer grid later than a fresh start with centred heads.

The heads have no part in making, testing or removing items. So on one stream the pair has
exactly the items of weeding alone, and only what the heads make of them differs. The runner
refuses a run where that fails.

**After the change.** [Times](../runs/e2-pair/table.csv) are medians in pulls after the change
on the finer grid. Each error is the mean over the three streams, over the last 10,000 pulls.
The target is about 0.0063 at 16 drawers and 0.0064 at 64.

| Drawers | Found items | Neither | Centred alone | Weeded alone | Both | Fresh start, centred |
|---|---|---:|---:|---:|---:|---:|
| 16 | At most 2N: time | 512,000 | 362,039 | 181,019 | 152,219 | 152,219 |
| 16 | Error | 0.00380 | 0.00324 | 0.00037 | 0.00041 | 0.00033 |
| 16 | Copies removed: time | 1 of 3 | 1 of 3 | 181,019 | 152,219 | 128,000 |
| 16 | Error | 0.03897 | 0.03878 | 0.00058 | 0.00057 | 0.00045 |
| 64 | At most 2N: time | 2,896,309 | 2,048,000 | 2,048,000 | 1,722,156 | 2,048,000 |
| 64 | Error | 0.00319 | 0.00112 | 0.00056 | 0.00044 | 0.00047 |
| 64 | Copies removed: time | 0 of 3 | 0 of 3 | 1,722,156 | 1,448,155 | 1,722,156 |
| 64 | Error | 0.05450 | 0.05408 | 0.00089 | 0.00050 | 0.00049 |

- **At 64 drawers the gains add up.** Against weeding alone the final error is 0.80 times as
  large for the learner with 2N items, and 0.56 times for the one that removes copies. Centring
  gives [0.71 and 0.54](../runs/e2-pair/verdict.json) on the usual stream, before the
  change.
- **Centring does not replace weeding.** Without copies, a learner that keeps its stale items
  misses with either kind of head.
- **The miss at 16 drawers.** With 2N items the final error is 1.103 times that of weeding
  alone, and 1.1 was allowed. The second-half error is 1.06 times as large, and the recovery is
  one check earlier. Both errors are about a fifteenth of the target. A fresh start, where no
  item goes, shows much the same: centred it ends 1.08 times as high as with today's step. So
  the excess looks like the price of centring at this size and not of the pair. We looked at
  that only after the miss.

**Without a change** no item went as stale on these streams, neither on the usual one nor on the
long one. Copies went as they do without weeding. The pair is then centred heads alone, figure by
figure. So weeding costs no accuracy and no time to arrive here. It does cost memory for the looks
that go on. At 64 drawers the learner without copies keeps 12,792 further numbers for its items at
the end of the long stream, against 456 without weeding.

**One half is still the right place for the weight.** Centring changes what a head learns on. Its
weights still read the plain inputs, so the weight of an item that goes has the same meaning as in
today's heads. A [test](../test/test_growth.ml) shows what follows: the heads go on exactly as if
the item had stayed, at one half and with its mean there. The other choice is the item's own mean.
In the workshop the two are close. In the long run a convention drawer is at one half, and a sticking
drawer at 16/31 with 16 drawers and at 64/127 with 64. Over the 12 runs of the pair 204 items went by
their own look. The change had made 202 of them stale, and two stood for a cause that had not
changed. Their means were within 0.023 of one half. At one removal, moving the weight in at the mean
would have changed the heads' answers by at most about 0.0052 as a root mean square over the heads. We had
expected no single answer to change by more than about 0.02. That was not measured. The root mean
square only says that none could change by more than 0.033. Where causes are far from even, the mean
would keep a head's average answer in place and one half would not. So look at this again before such
a world.

**Old means hold nobody back here.** In one more arm every mean starts again at the change, which
only that learner is told of. Its errors differ from the pair's by less than 0.01%, and it recovers
at the same check on all 12 streams. So the old means did no harm. This is how far they were off.

- *The inputs that last keep their means.* Over the inputs that were there at the change and at the
  end, none had a mean after it more than 0.013 from the one before.
- *Stale items do move, and then they go.* From the change until it went, a stale item's mean was up
  to about 0.113 from its old one at 16 drawers and about 0.070 at 64.

We did not measure what all these old means together add to the length of a head's input. In a world
where the means of lasting inputs move far, the most direct help is a mean that forgets old pulls. We
did not add one, since nothing here could test it.

**What does hold heads back is their small step.** Exact beliefs show it, because they are right
from the first pull after the change. At 64 drawers, centred heads that go on now recover on all
three streams, where today's miss on all. But they need 2,435,496 pulls, and new heads need 107,635.
If only their steps start again they need 107,635 too. If only their means do, nothing changes. A
learner that finds items is spared this, because each new item starts the steps again.

**What this means for the next series.** Use both settings at 64 drawers and above, with the
learner that removes copies. It had the earliest recovery and needs one item for each cause. At 16
drawers the pair is safe but gains little. At 256 drawers the pair has not run. As long as no
stale item goes, it is the learner with centred heads that
[arrived there](#why-do-accurate-items-miss-at-256-drawers).

#### Does the smallest learner recover at 64 drawers?

The smallest learner that finds its own items removes both the
[copies](#can-a-learner-manage-with-n2-items) and the
[stale items](#removing-items-in-a-world-that-changes). It ends with one item for each cause. At 16
drawers it recovered on all 30 fresh streams. At 64 it had run on three development streams only.
This series asks whether it recovers there as well as its own fresh start, and whether it does so
only when stale items go.

**Yes to both.** It recovers on all 30 fresh streams and is faster than its fresh start. The same
learner with its stale items recovers on none.

**Protocol.** The changed world, its lengths and [the rule for Q3](#the-rule-for-q3) stay as they
are. The [arms, commands, rule, answers and predictions](../runs/e2-lean/settings.json) were fixed
and pushed before the first of these streams was made. Use seeds **20271 to 20300**. All three
arms remove copies and have centred heads, which the study above chose.

- **Kept.** The learner goes on with all its items.
- **Weeded.** The same learner also drops an item when a pull it relies on stops working.
- **Fresh start.** A new learner starts at the change.

**What answers the two questions.** An arm that goes on recovers *as well as* its fresh start if it
recovers on more than 15 streams and is faster than the fresh start or shows no clear difference. It
does not if it misses on more than 15 or is slower. Anything else is no verdict. The arms are judged
only if the kept one had arrived before the change on more than 15 streams.

| Weeded, as well as the fresh start? | Kept, as well as the fresh start? | What follows |
|---|---|---|
| Yes | No, and slower than the weeded arm | It recovers, and **only when stale items go** |
| Yes | No, but not clearly slower than the weeded arm | It recovers. Stale items are not shown to be the reason for the other's delay |
| No | No, or no verdict | It does not recover as well, so the second question does not arise |
| Any answer | Yes | Stale items need not go |
| Otherwise | | The 30 streams leave the question open, and no stream is added |

Slower means here what it means in the rule, a lead of at least 12 streams. The second condition in
the first row is the one that the rule for Q3 has for the arm that deletes its items. That arm does
not run here, so this series says nothing on garbage collection for the learner with 2N items.

**Result.** All 90 runs finished and none failed. The [first row](../runs/e2-lean/verdict.json)
holds. Times are [medians](../runs/e2-lean/table.csv) in pulls after the change. In brackets is what
was predicted.

| | Kept | Weeded | Fresh start |
|---|---:|---:|---:|
| Arrive before the change | 30 of 30 (30) | 30 of 30 (30) | |
| Recover | 0 of 30 (0 or 1) | 30 of 30 (30) | 30 of 30 (30) |
| Time, finer grid, decides | | 1,722,156 (1,448,155) | 2,048,000 (1,722,156) |
| Time, doubling grid | | 2,048,000 (2,048,000) | 2,048,000 (2,048,000) |
| Streams [later](../runs/e2-lean/pairs.csv) than the fresh start | 30 (29 or 30) | 0 (0 to 3) | |
| Tied with it | 0 | 3 (6 to 13) | |
| Earlier | 0 | 27 (16 to 23) | |
| Items at the end | 32 (32) | 24 (24) | 24 (24) |

The kept arm is also later than the weeded one on all 30 streams.

**The error that is left**, as means over the last 10,000 pulls of all 30 streams. The target is
about 0.0064. All streams of the kept arm miss, so its column is also the error of the misses.

| Drawers | Kept | Weeded | Fresh start |
|---|---:|---:|---:|
| All | 0.05077 (0.055) | 0.00044 (0.0005) | 0.00046 (0.0005) |
| Conventions | 0.10088 (0.11) | 0.00048 | 0.00049 |
| Sticking, stayed | 0.00062 | 0.00051 | 0.00059 |
| Sticking, new | 0.00082 | 0.00060 | 0.00062 |
| Coin, stayed | 0.00043 | 0.00026 | 0.00028 |
| Coin, new | 0.00077 | 0.00025 | 0.00026 |

- **Why the kept arm never recovers.** A stale item goes on speaking for the handles it chose. At
  the change every handle of the eight new groups was spoken for, on every stream. So none of these
  groups ever got an item. The eight drawers that began to stick all got one. The kept arm ends with
  its 24 old items, 16 of them stale, and these eight.
- **What weeding does.** On each stream all 16 stale items went, the last one after a median of
  186,000 pulls. By the end every new cause had an item. The first of these came before the last stale
  item had gone, on every stream. Seven more items went over the 30 streams though
  their cause was the same, where at most five were predicted. Each had chosen a wrong pull.
- **What the past is worth.** The items of the eight sticking drawers that stayed remain. On
  22 streams the weeded arm recovers one check before its fresh start, on five two checks before, and
  on three at the same one. The median time is 16% shorter. The doubling grid does not show this
  gain.
- **Where the predictions were wrong.** Both arms that recover took one check longer than the three
  development streams had suggested, and the weeded one led on more streams.

**What this means for a learner that goes on.** A learner that makes no second item for what an old
one covers has to keep testing its items in a changing world and drop those that fail. If not, old
items hide the new causes from it for good. If so, it needs no word of the change, and does better
than starting again.

**What this does not show.** There was one change, at one moment, and no old group stayed whole. The
kept arm had twice the usual stream to recover, and no longer. At 256 drawers no learner has met a
change.

#### Does the faster search work in a world that changes?

**Yes, if every handle goes on looking. The learner then recovers in 0.55 to 0.84 times the pulls
that the slower search needs, on all three streams at 16 and at 64 drawers.** Where the world does
not change, it is the faster search as before, figure by figure. But it no longer beats a new learner.
This is exploratory, on seeds 20031 to 20033, and no verdict changes.

**The question.** With [the faster search](#can-the-learner-search-for-several-items-at-once) a
handle watches 1,024 of its own pulls, its *look*. It then picks the pulls that matter to it, and an
item starts with that choice. The handle never looks again. After a change the choice can be wrong
in three places: at a handle whose stale item went, at a handle that another item had spoken for,
and at a coin that begins to stick. The learner that
[recovers at 64 drawers](#does-the-smallest-learner-recover-at-64-drawers) drops stale items and has
the slower search. Can it have the faster one?

**Two forms.** Both drop copies and stale items and have centred heads. Nobody tells them of the
change.

- **Again.** Every handle looks again over each next 1,024 of its pulls. The newest choice replaces
  the old one. If the handle has an item, the look also says whether that item is stale, and the
  handle goes on with the choice of the same look.
- **Narrow.** A control. A handle looks again only while it has an item. So only a handle whose item
  went gets a new choice.

A handle whose last look found nothing does not ask for an item. An item without a pull of its own
could never turn stale, and would keep its handle for good.

**Old evidence needs no rule of its own.** A handle asks on its last 512 pulls. That is half a look, so its
evidence is always fresher than its choice. No coin got an item in any run.

**Protocol.** The [rule and the predictions](../runs/e2-again/settings.json) were written down before
the first run. The streams are those of [centred heads and removal
together](#do-centred-heads-and-the-removal-of-stale-items-work-together), with the change after 65,536 × N pulls. Times are on a grid of 16 checks
per doubling, 4.4% apart. The faster search recovers *at least as early* at a size if it does so on
all three streams and is later on none. Suppose that chance alone decided which search is earlier, that
the streams were independent and that no two times were equal. That would then still happen once in
eight times. Equal times count for the faster search, so with them it would happen more often. There
were none. So this shows a large difference and could not show a small one.

**One more change.** A handle's looks end after every 2,048 × N pulls on average. The usual change
comes after 32 of them, close to the end of a look, which helps handles that look from the first
pull. So in a second world the change comes half a look later.

**Result.** [Times](../runs/e2-again/table.csv) are medians in pulls after the change.
[Each stream](../runs/e2-again/seeds.csv) agrees with its median: the faster search is earlier on all
twelve pairs. The [verdict](../runs/e2-again/verdict.json) is yes at both sizes, for both changes.

| Drawers | The change comes | Slower search | Again | Again, new at the change | Narrow |
|---|---|---:|---:|---:|---:|
| 16 | At the usual step | 152,219 | 98,701 | 72,882 | 0 of 3 |
| 16 | Half a look later | 133,667 | 103,071 | | |
| 64 | At the usual step | 1,386,758 | 899,201 | 824,571 | 0 of 3 |
| 64 | Half a look later | 1,512,270 | 899,201 | | |

At the usual step the last cause has its item after a median of 552,696 pulls at 64 drawers, where the slower
search takes 1,250,304. At 16 it is 74,424 against 128,883.

**Without a change nothing is lost.** On the usual stream *again* makes the same items at the same
steps as the recorded search, with no copy and the same errors. A stream three times as
long begins with the same pulls, and there *again* has the same errors at every check. After them no
item came and none went. A handle has pulls for 96 looks there on average. The recorded faster search
did not run at that length.

**Looking again only where an item went is not enough.** The narrow form misses on all six streams. The
drawers that began to stick got no item on five of them, and only one of eight on the sixth. As coins
their handles had chosen nothing, and they never look again. Handles that others had spoken for ask with their old
choices. At 64 drawers 122 of its 147 new items came with a wrong pull.

**A look that lies across the change can mislead.** Such a look sees both worlds.

| | Items made after the change | Came with a wrong pull | Copies made |
|---|---:|---:|---:|
| 16 drawers, usual step | 13 | 1 | 0 |
| 16 drawers, half a look later | 21 | 8 | 5 |
| 64 drawers, usual step | 53 | 5 | 3 |
| 64 drawers, half a look later | 73 | 24 | 12 |

These are sums over three streams. Every item with a wrong pull went by its own look. That took at most a
look or two, and recovery was hardly later. But an item can also miss a pull. It then stays
incomplete, since a pull that begins to pass changes nothing. This happened twice in the second
world, once at each size. At 64 drawers that stream ends with an error of 0.00072 where the slower search has 0.00047.
The target is 0.0064. The geometric mean over the three streams puts the final error there at 1.17
times that of the slower search. At the usual step it is 0.91 times. The rule sets no limit on this
after a change.

**It is later than a new learner,** on all six streams. The median is 1.09 times as long at 64
drawers, which our rule still calls not late, and 1.35 times at 16, which it calls late. The slower
search was [earlier than its own fresh start](#does-the-smallest-learner-recover-at-64-drawers) at
64. That is because its fresh start is slow. Both searches wait about one look until the stale items have gone, and
the old items that still hold save a fast search much less. Another cost may be the small step of
the waiting tests. It starts again only when an item comes, and the first one came 37,000 to
38,000 pulls after the change at 16 drawers and about 130,000 at 64. We did not test that.

**What it costs.** Every handle keeps the counters of its watch for good: 4,160 at 16 drawers and
65,792 at 64. The recorded search needs them only until the first look.

**Was it foreseen?** Yes, but for one thing. The times of *again* and of its fresh start, the misses of the
narrow form and the unchanged search all came out as predicted. We had expected a change half a look
later to cost up to a look more. It cost at most a few thousand pulls in the median.

**What this means at 256 drawers.** A study of
[recovery there](https://github.com/lukstafi/deep-schema/issues/129) should take *again*. The slower
search needs 22.8 to 24.4 million pulls there for its last item, and the faster one 5.8 to 6.9. A look is
524,288 pulls at that size, which is short beside either. Expect it to recover sooner than with the slower
search, and not sooner than a new learner. No learner has met a change at 256 drawers yet.

**What this does not show.** There was one change on each stream, and no old group stayed whole. A cause that only
gains pulls goes unnoticed. The learner that keeps its copies did not run. Three spent seeds do
not say how often a look across the change leaves an item incomplete.

### A decision readout

Give each drawer a value and reward the agent that value when a pull
opens it. Act greedily on value times predicted chance of opening, with
exploration ε. Change the values at a fixed step. For each state source
report the regret over the next 1,000 steps against acting on the exact
filter under the same exploration, at ε = 1, 0.3, 0.1 and 0.03. At
small ε the stream covers few drawers. The filter's own answers for
the rest drift to their limits, one half for a convention drawer and
one for a sticking drawer. Count the answers that lie more than 0.25
from the filter's for the same drawer at the same step. A scalar
critic trained on the old values is the reference that has to relearn.

## E3 · The drawer game

This is the two-step game for questions that run for more than one
step. Everything in it can be enumerated, so it checks the build.

Use two binary variables. A visible mark m is red or blue. The hidden
workshop convention b reverses the mapping between marks and handles.
The correct handle is m XOR b. Draw b with a fair coin for each
workshop and hold it fixed there. Draw m with a fair coin at every
episode, independently of b, of the calibration and of earlier
episodes. At each episode start give one calibration trial with a
known mark, chosen handle and success bit. This identifies b. The
fair mark matters. With a mark that is red nine times in ten, one
fixed handle succeeds nine times in ten and beats inspecting at any
cost above 0.1.

Each episode has two decisions and a terminal outcome.

1. Observe the mark and choose **inspect** or **skip**. Inspection leaves
   the mark visible at the second decision and costs one inspection.
   Skipping hides it. Insert a controllable number of neutral observations.
2. Choose **left** or **right**, then observe success and terminate.
   No policy gets the hidden bit as input. The evaluator may use it.

Log both behaviour probabilities and the observations the actor could
see. Start with uniform random actions and 10,000 episodes per seed.
Use γ=1 until termination and two cumulants, terminal success and the
inspection count. Use λ in {0, 0.5, 1}. Each head conditions on a first
action and a fixed continuation. First compare always-left and
always-right. Add a policy that chooses the correct handle from the
calibration and the visible mark, and flips a fair coin when the mark
is hidden. Compute every answer by backward induction over the
observable history. Branch simulator copies for evaluation only. Never
insert an unobserved branch into the training log.

**Support.** Raise the probability of the behaviour's preferred action
from 0.5 to 0.9, 0.99 and 1. Report each head's error against its
visit count and the relative spread of its weights. At 1 the other
action has no support. The learner must flag that answer even when a
shared feature offers a guess.

**A change of goal.** Keep a library of fixed policies. Hold the
forecasts fixed and change the cost of an inspection from 0.2 to 0.8.
Choose the policy with the highest predicted utility at the start of
the episode, after the calibration and before the mark. The library
above has a strict reversal between those costs: inspecting is worth
0.8 against 0.5, then 0.2 against 0.5. Compare a scalar critic trained
at the old cost, one that keeps learning after the change, and a
tabular one-step model fitted to the same log and solved by backward
induction. With exact forecasts the bank is right at once, the frozen
critic is wrong until retrained, and the model matches the oracle
wherever the log has support. Report the episodes each needs. A
library that adds the remember-the-mark policy has no reversal, since
skipping then gives success 1 at both costs. Use it as the control in
which the critic should not lose.

**Outside what was predicted.** Any outcome that is a function of
success and the conditioning history can be computed from the existing
forecasts. A goal outside them needs an outcome with randomness of its
own. Let each pull make a noise with probability q_L or q_R by handle,
fixed per seed, unequal, logged and predicted by no head. After the
change charge w per noise. The oracle values are 0.5 − w q_L for
always-left, 0.5 − w q_R for always-right and
1 − cost − w (q_L + q_R)/2 for inspecting and choosing correctly. Give
every learner the old log and no new episodes. The bank must add a
noise question and learn it off-policy from the log. The critic is
retrained on the log with rewards relabelled. Report the updates each
needs to reach the oracle ranking. The bank has no advantage here until
that count shows one.

### E3 results

The [confirmation runs](../runs/e3/confirmation/table.txt) use seeds
1 to 30. Each seed gives one workshop with a fixed convention. There
are no intervening observations. We kept the two-step setting from E1
on [development seeds 31 to 33](../runs/e3/development/manifest.json)
and on confirmation. Both sets of weights start at zero. The step is
0.1/(1 + n/1000), counting transitions from one.

At a given mark and first action we already know what the policy will
see at the pull. We can therefore look up one of three heads for each
outcome. They target left, right and a fair coin. The informed policy
uses the coin head only after skipping. A predictor can remember the
earlier mark even when the policy ignores it.

**Support.** The behaviour inspects with probability p and pulls left
with the same probability. Each row below covers 720 answers per λ
and state source. There are two marks, two first actions, three
policy questions (left, right and informed) and two outcomes on each
seed. The table below counts those questions. Require 30 visits and
30 pairs as in E1. Refuse a library comparison if any answer it
needs is missing. D averages the raw errors over the last 5,000
episodes for each answer, then over answers, including refusals.

| p | Refused | Seeds supporting the library | D at λ = 0, full history | D at λ = 0, visible only |
|---|---:|---:|---:|---:|
| 0.5 | 0 | 30 | 0.00000063 | 0.04174 |
| 0.9 | 4 | 29 | 0.02727 | 0.05335 |
| 0.99 | 240 | 0 | 0.14887 | 0.14976 |
| 1 | 540 | 0 | 0.21875 | 0.21875 |

The run also counts each trained head once. After inspection the
informed question reuses one fixed handle. Counting the coin head
in its place raises refusals from 540 to 600 at p = 1, since the
coin needs evidence for both handles.

The [individual answers](../runs/e3/confirmation/support.csv) show
why first visits alone mislead. At p = 0.9 seed 25 skipped on red 457
times but pulled right afterwards only 27 times. At p = 1 even 10,000
inspections give no evidence for pulling right. Regret was zero on
every [supported comparison](../runs/e3/confirmation/coverage.csv)
at both costs, for both sources and all three λ values. This choice
can hide large errors. Before the mark, the fixed handles tie and
inspection is 0.3 away from them at either cost.

Under uniform behaviour the limit at λ = 0 is what the predictor
can see. After a skip the visible cells pool the two marks. The
one-step answer they supply for a fixed handle is near a half even
though the earlier mark determines success. At λ = 1 the outcome
reaches the earlier cell through the trace. D for the visible cells
falls to 0.00021.

Passing the support test still leaves room for large errors. With
full history at λ = 0, supported answers account for over 99.9% of
the mean D at p = 0.9 and 60% at p = 0.99. At p = 1
almost all the error is on refused answers. The means below split
the same policy questions by their support at the end of the log.

| p | λ | D on supported answers | D on refused answers |
|---|---:|---:|---:|
| 0.9 | 0 | 0.02741 | 0.00236 |
| 0.9 | 1 | 0.00062 | 0.00000010 |
| 0.99 | 0 | 0.13408 | 0.17846 |
| 0.99 | 1 | 0.02652 | 0.17974 |

Consider the full-history head for success after pulling right.
Group its answers across all four settings by the number of times
right followed that first action at that mark. The weight at a pull
is its target probability divided by its behaviour probability. Its
relative spread is the standard deviation divided by the mean.

| Right pairs | Mean first visits | Mean relative spread | D at λ = 0 | D at λ = 1 |
|---|---:|---:|---:|---:|
| 30–99 | 2,745 | 6.59 | 0.26067 | 0.02262 |
| 100–999 | 4,499 | 3.01 | 0.00134 | 0.00000010 |

At p = 0.9, seed 2 skipped on red 476 times and pulled right on
38 of them. Success was certain. The final answer at λ = 0 was
only 0.208. The first step here learns from a pull prediction
based on very few observed outcomes. At λ = 1 the answer reached 0.868
on the same log. [Which step is slow?](#which-step-is-slow)

**Cost.** Use full history and the uniform log. The model fits the
successor and inspection count for each first step and success for
each pull. Work back through each fixed policy. All selectors average
over the two equally likely marks before choosing. The bank and
model switched immediately on all 30 seeds at every λ. The frozen
critic kept choosing inspection, losing 0.3 per episode. The continuing
critic kept both weight vectors and its step schedule. On 10,000 new
uniform episodes it took a median 671.5, 613 and 599.5 episodes at
λ = 0, 0.5 and 1 to choose an optimal handle and stay with an optimal
choice. With remembered skip added, all four chose it immediately
and stayed right. Its oracle value is 1 at both costs.

**Noise.** Start again at cost 0.2. Charge 1 per noise. The noise
probabilities are 0.1 and 0.9, with left quieter on even seeds and
right quieter on odd ones. The quiet fixed handle is worth 0.4,
inspection 0.3 and the loud handle −0.4. Each arm gets one pass over
the original uniform log, in order, with a fresh step schedule.
The bank fits only noise. One critic keeps both old weight vectors
and the other starts at zero. All three reached the full strict
order on all seeds.

| λ | Bank | Critic from old weights | Critic from zero |
|---|---:|---:|---:|
| 0 | 752 | 752 | 92 |
| 0.5 | 518 | 518 | 193 |
| 1 | 3,465 | 3,465 | 3,465 |

These are median replayed transitions until the order stayed right
through the end. Check after each episode, including the starting
point. Each transition updates two heads per arm. A first hit can
be brief. At λ = 1 the bank first got the order right after a median
71 transitions. The [paired records](../runs/e3/confirmation/decisions.csv)
show no advantage in sustained ranking for the bank here. Reusing
forecasts saved learning when only the price changed. It gave no
such saving for this new outcome.

The three fits share more than the log. The [linearity test](../test/test_drawer_log.ml)
checks that fitting a weighted sum of outcomes gives the same weights
as combining separate fits with the same steps. During replay the bank
and the critic from old weights therefore learn the same noise term.
They differ by how much further training changes the old utility.
Equal median times here need not hold on another log. The critic
from zero reproduces the bank’s scores at the end of the pass, up to
rounding.

The critic from zero can get the order right while its scores are
still small. The bank starts with inspection ahead by about 0.3.
After 1,000 episodes on [seed 2](../runs/e3/confirmation/blocks.csv)
at λ = 0 both ranked the policies correctly. The critic from zero
valued inspection at 0.237 and the bank at 0.321, against 0.3.

### Which step is slow?

On [seed 2](../runs/e3-lag/seed-2.csv), the answer after skipping on
red was 0.208, but the prediction at the pull itself was only 0.235.
Even if the earlier answer had caught up at once, it would still
have been far from 1. Changing how fast the pull learns raised the
two predictions to 0.742 and 0.863.

The 0.868 at λ = 1 on that log reflects several changes at once.
In the [update rule](../lib/gq.ml), a right pull passes its error
straight to the earlier answer. At p = 0.9 the target always pulls
right and the behaviour does so one time in ten. Their ratio of 10
multiplies that error in the earlier update. The GQ correction also
vanishes at λ = 1. The comparison below holds λ fixed.

Take just success for always-right, with full history and λ = 0.
Run two learners on each log. Both use 0.1/(1 + n/1000) and count
all transitions at the first decision. At the pull one keeps that
count. The other counts only visits to this handle after the same
mark and first action, starting at one. Use the same step for both
weight vectors.

Read each learner twice before each episode's updates. The first
answer learns from the prediction at the pull. We can also read
that prediction directly. We already know the next cell and there
is no reward on the way there. This removes the wait for the earlier
answer to catch up while keeping every update the same. It would
require a model if the next cell were uncertain.

The [paired runs](../runs/e3-lag/table.txt) use seeds 31 to 33 for
development, replay 1 to 30 and confirm on 34 to 63. Here is last-half
D on the 30 fresh seeds. Average over answers passing the original
30 visits and 30 pairs at the end, then over seeds. The spread is
one standard deviation across seeds. At p = 1 no right pull qualifies.

| p | Supported out of 120 | Global, first | Global, pull | Visits, first | Visits, pull |
|---|---:|---:|---:|---:|---:|
| 0.5 | 120 | (8.1 ± 2.8) × 10⁻⁷ | (5.3 ± 1.9) × 10⁻⁷ | (1.4 ± 0.7) × 10⁻¹² | (2.5 ± 1.3) × 10⁻¹³ |
| 0.9 | 119 | 0.131 ± 0.021 | 0.120 ± 0.020 | 0.019 ± 0.007 | 0.007 ± 0.004 |
| 0.99 | 60 | 0.269 ± 0.039 | 0.267 ± 0.038 | 0.023 ± 0.011 | 0.020 ± 0.010 |
| 1 | 0 | — | — | — | — |

Right opens the drawer on just one mark. On the other mark the
answer starts at the correct zero and stays there. For each first
action with both marks supported, mean D is half the D on the mark
where right succeeds. After a skip at 0.9, only
[seed 38](../runs/e3-lag/seed-38.csv) lacks support on the mark
where right fails. Its D of 0.570 for the global first answer
enters the average in full and widens the spread.

**The pull step dominates.** At p = 0.9 after a skip, changing that
step alone lowered D by 0.228 ± 0.053. Removing the wait alone
saved 0.024 ± 0.008. At p = 0.99 only inspections qualified. The
savings were 0.246 and 0.003. These effects need not add. After a
skip at 0.9 the faster learner still lost 0.026 to the wait.

The two predictions also interact. GQ corrects the pull weight at
the first decision, even on episodes that then go left. This can
hold the pull prediction down. Disabling that correction gives the
TD control. With the global step this lowered D at the first
decision by 0.104 after a skip at 0.9 and 0.120 after inspection
at 0.99. In both cases dropping the correction helped more than
removing the wait and less than changing the pull step.
[E1](#e1--two-benchmarks-with-published-answers) also found that
the correction can delay settling. Even under TD the step mattered
more than the wait after a skip at 0.9, saving 0.153 against 0.030.

For decisions in this game, keep the support test and count visits
when learning from pulls. The mark, calibration and handle determine
success here. This comparison cannot tell us how much extra variance
a larger step would bring with random outcomes. Check errors on
separate logs before trusting a small lead. If errors could reverse
the ranking, collect more examples of the rare pair before acting
on that lead. The fixed handles tie here, so this comparison
establishes no gain in regret.

## E4 · Speech frames

Holmes and Isbell ran their learner on the
[Japanese Vowels](https://doi.org/10.24432/C5NS47) recordings: 640
utterances by nine speakers, each 7 to 29 frames of 12 cepstral
coefficients, released under CC BY 4.0. They cut each coefficient into
five values, treated the first and second half of an utterance as two
actions, and predicted every sensor's next value. They report 30.3%
wrong for a predictor that repeats the current value, 4.6% for their
learner with two context conditions and 1.2% with three, while
learning. On test the figures were 9.0% and 1.6%. Invented items
were switched off. According to [Figure 2](https://proceedings.neurips.cc/paper/2004/file/18bb68e2b38e4a8ce7cf4f6b2625768c-Paper.pdf),
they stopped adding schemas but kept updating their reliabilities.

**Repeating the current value gave 26.75% wrong while learning** and
26.78% on test in [our run](../runs/e4/table.txt). The training gap
from 30.3% is 3.55 percentage points, larger than the spread across
our arms on training. Their bin edges are unknown. We treat the
tables as **not comparable**. We reproduced neither the baseline nor
the lower figures, and the step to 1.2% remains unexplained.

The item arms start at repeat. Stress lowers the threshold for
creating an item. Its number limits how many items can be kept.

Each wrong call counts once per sensor. Binary log loss scores each
of the five possible values separately. It penalises a confident
mistake more heavily. Both measures are better when lower.

| Arm | Wrong (online) | Wrong (frozen) | Log loss (online) | Log loss (frozen) |
|---|---:|---:|---:|---:|
| Repeat | 26.75% | 26.78% | 0.73992 | 0.74082 |
| Current sensors | 29.59% | 30.37% | 0.29408 | 0.31056 |
| Add sensor pairs | 29.51% | 27.87% | 0.28947 | 0.28381 |
| Add a trace cell | 29.62% | 30.43% | 0.29374 | 0.31035 |
| Add a GRU | 29.62% | 30.39% | 0.29376 | 0.31029 |
| Current sensors from repeat | 27.20% | 29.85% | 0.30372 | 0.29505 |
| Items from repeat | 27.20% | 29.85% | 0.30372 | 0.29505 |
| Stress 1 | 27.21% | 29.88% | 0.30372 | 0.29508 |
| Stress 4 | 27.20% | 29.92% | 0.30376 | 0.29520 |
| Stress 16 | 27.17% | 29.77% | 0.30417 | 0.29519 |
| Stress 64 | 27.16% | 29.97% | 0.30548 | 0.29673 |
| Stress 120 | 27.14% | 30.04% | 0.30573 | 0.29691 |

Repeating made the fewest wrong calls on both splits. It also had
the highest log loss. It gives only zeros and ones, so the penalty
for each mistake depends on the clip at 0.001 and 0.999. Among heads
started at zero, pairs led on both measures. The cells barely changed either
score. Both lowered log loss slightly compared with current sensors
alone.

In 48,048 training calls the trace cell made 13 more mistakes
and the GRU made 15 more.

### Learning to repeat and predicting changes

For both actions, give each head weight one on its own current
indicator and zero elsewhere. This repeats exactly before the first
update. Compare these heads with the same heads started at zero.
Both see the same frames and take the same steps. Count a change
when that sensor moves to another bin. Each fraction gives mistakes
over calls. Log loss averages all five answers per call.

| Start and outcome | Wrong (online) | Wrong (frozen) | Log loss (online) | Log loss (frozen) |
|---|---:|---:|---:|---:|
| Fixed repeat, stay | 0/35197 | 0/46718 | 0.00100 | 0.00100 |
| Fixed repeat, change | 12851/12851 | 17086/17086 | 2.76370 | 2.76370 |
| Zero, stay | 2747/35197 | 4842/46718 | 0.16393 | 0.21031 |
| Zero, change | 11471/12851 | 14537/17086 | 0.65054 | 0.58467 |
| Repeat, stay | 749/35197 | 4192/46718 | 0.10461 | 0.19342 |
| Repeat, change | 12318/12851 | 14855/17086 | 0.84907 | 0.57295 |

**Learning to repeat accounts for most of the online gap.** Starting
at repeat cut the excess over fixed repeat from 1,367 mistakes to
216. The heads got 533 changes right but lost 749 calls on sensors
that stayed put. Starting at zero caught more changes and gave lower
online log loss, at the cost of many more false alarms.

Most of the cost of learning to copy came early. In the
[first 1,000 training transitions](../runs/e4/blocks.csv), the heads
started at zero made 837 more mistakes than fixed repeat. Those
started at repeat made just 3 more. By transitions 3,000 to 3,999
(counting from zero), the gaps were much closer at 178 and 137.

**On frozen test the tradeoff accounts for most of the gap.** Even
from repeat, the heads lost 4,192 stays to gain 2,231 changes. That
leaves 1,961 extra mistakes, close to the 2,293 from zero. Both
starts beat fixed repeat on log loss on both splits.

For the item comparison start both the current heads and the heads
with items at repeat. Give the item inputs zero weight. This gives
both arms the same first prediction and removes the large online
cost of learning to copy. Keep fixed repeat as a separate baseline.
Starting with confident zeros and ones raises log loss in the first
100 transitions to 0.648 from 0.436. Compare online log loss between
arms with the same start. Even over the whole pass, the repeat start
costs 0.30372 against 0.29408 from zero for the current heads.

### Can items stay switched on?

**Creation can stay on, but the reference test made no items.**
Of 120 questions, 91 had enough data and the right frequency of
success at step 2,000. History explained at most 8.90% of their
squared error, short of the required 10%. The best shares at 3,000
and 4,000 were lower still. The scores matched the current heads
started at repeat throughout.

How much could the heads carry? In the stress runs only, lower the
required share to −0.1 as in E1. This can admit a predictor that
does worse than guessing zero error. Give each passing question
one permanent item, up to the limit. A refused question can ask
again. To test an item's use, hold its input at its training mean
and score the frozen heads again. Count it as useful if this costs
at least one extra mistake. The last column gives the change in
mistakes when holding **all** inputs from items at once.

| Arm | Requests | Refused | Made | Kept | Useful | All held |
|---|---:|---:|---:|---:|---:|---:|
| Items from repeat | 0 | 0 | 0 | 0 | 0 | 0 |
| Stress 1 | 222 | 221 | 1 | 1 | 0 | -24 |
| Stress 4 | 220 | 216 | 4 | 4 | 0 | -116 |
| Stress 16 | 207 | 191 | 16 | 16 | 4 | -338 |
| Stress 64 | 151 | 87 | 64 | 64 | 17 | -942 |
| Stress 120 | 100 | 0 | 100 | 100 | 4 | -1042 |

**The run finished with 100 live items and no refusals.** Two of
the four useful items joined at step 4,000. Each had just four
updates before training ended. Holding them individually cost
four and two extra mistakes on test.

Compared with the matched heads, the 100-item arm saved 29 mistakes
online but made 118 more on test. Only the limit of 16 reduced
frozen mistakes, by 50.
Every stress run raised frozen log loss. There is no clear size at
which harm begins. Keep the reference threshold on this evidence.

On the same test transitions, the live inputs made 19,165 mistakes,
the test means made 18,171, and the training means made 18,123.
Holding all 100 inputs at their training means **saved 1,042 mistakes**.
Removing frame-to-frame variation at the test means saved 994 mistakes.
Swapping in the training means saved 48 more.
Variation within actions accounts for most of the improvement.

For each item, average its live value over all scored test transitions
within each target action. The target action is the half of the utterance
containing the frame being predicted. Give each transition equal weight.
On replay, pass that action's mean to the head in place of the live value.
The item still advances with its final weights. The training mean
pools both actions and includes predictions made while the item was
still learning. The remaining difference combines any shift between
recordings with those changes in pooling and weights. This comparison
leaves the contribution of a shift between recordings undetermined.

These [comparisons](../runs/e4/manifest.json) use the same frozen heads
and items from one ordered split. Only the inputs passed to the heads
change on replay. The test means read the test recordings, so they serve
as a retrospective diagnostic. The comparison leaves open what would
happen if the heads learned with constant inputs from the start.

#### How a question gets an item

Each action, sensor and bin gives one yes or no question. Test
the error of the answer just scored. History follows the E1 rule
using that bin's indicator as the observation. Start each utterance
with empty history. Use [Carry 128](#how-much-of-creation-is-start-up)
and check every 1,000 transitions. Require 512 errors after warm-up
and a success rate from 0.1 through 0.9 in that window. Admit in
order of decreasing share, breaking ties by action, sensor and bin.
Choose the whole group before clearing the other questions' windows.
Keep their fits. Local consistency and exhausted context are
recorded separately and do not admit items.

Use the [one-item graded rule](#e1-with-one-item) for each winner.
Start each utterance at 0.5. The current bit and the action that
produced it select an offset and a slope on the previous value.
Start them at 0.5 and zero. Fit the resulting prediction when
the target action matches, using the one-item step starting at
0.1. Give the new input zero weight on every head. During test
the items still advance, with all fits and admissions frozen.

### Stream and updates

Fit five bins per sensor on all frames of the 270 training utterances.
The four [upper edges](../runs/e4/edges.csv) are the sorted values at
ranks 20%, 40%, 60% and 80%, rounding ranks up and counting from one.
Ties go in the lower bin. Use these edges unchanged on test.

Predict each frame after the first from its predecessor. The action
says which half the target frame belongs to, with an odd middle
frame in the first half. Score all twelve sensors before updating
once per transition in file order. After 4,004 transitions freeze all
weights and score the 5,317 transitions in the 370 test utterances.
Start each utterance with empty memory, even on test.

Each action has a separate linear head for each sensor and possible
value. Pick the largest answer, breaking ties toward the lowest bin.
Except for the repeat start, heads start at zero. They read a
constant and the 60 indicators of current values. Pairs add the 66
combinations of two sensors, each with 25 possible values.
Each cell instead adds 16 numbers from the
current indicators and the action that produced the current frame,
with seed 1 for the initial weights. Take a gradient step on half
the sum of squared errors against the 60 next indicators. Use 0.2
divided by the sum of squared inputs for the heads, so the many
active pairs do not inflate the step. Use 0.01 for the cell.

Speech has no exact filter here, so there is no D. The
[manifest](../runs/e4/manifest.json) gives the share of answers
outside the unit interval alongside the scores above.

## Minimal run to schedule first

Build the float/reset generator and its filter. Reproduce item 4 of E0
from exact arithmetic. Then run tabular one-step heads for 100,000
steps on one seed, with three heads for the reset question: a bias
alone, the current observation, and the previous action. D should
settle near 0.0739, 0.0324 and 0.0021.
This run needs no item, no recurrent state and no OCANNL. It should
take an afternoon and it exercises the generator, the filter, the
bank, the scoring and the record format.

**Result, 25 December 2026.** The run is
[bin/minimal_run.ml](../bin/minimal_run.ml), and its records are in
[runs/minimal-float-reset](../runs/README.md). With the step size of
each cell set to one over its count of updates, D over the last half of
the run averages 0.0738, 0.0324 and 0.0021 over 100 seeds. Each mean is
within two standard errors of the exact figure, and no single seed is
further than 0.0008 from it.

A constant step size leaves more. At α = 0.01 the three heads settle at
0.0748, 0.0335 and 0.0027, above their exact D by 0.0010, 0.0011 and
0.0006. For scale: a running average with step α would hold α/(2 − α)
of the variance of one outcome around its cell's answer if outcomes
within a cell were independent. Adding that to the exact D gives
0.0749, 0.0332 and 0.0027. Outcomes within a cell are not independent,
and the head that reads the current observation sits 0.0003 above the
figure, so it is a guide to the size of the gap and not a prediction.
The measured point stands: a head trained with a constant step settles
above its exact D by an amount of the order of α. E1 has to measure
that gap for each step size before it reads a D as a limit of a
learning rule, or let the step decay.

## Record for every result

Save a run manifest, the generator's seed and input hashes, per-step or
per-block records and a script that regenerates the tables. Include
rejected runs and the reason for each rejection. Record steps per
second, peak memory, and for each arm the number of parameters and of
updates. Estimate a confirmation budget from a pilot before launching
it. A wall clock comparison must name the host, device, backend and
precision.
