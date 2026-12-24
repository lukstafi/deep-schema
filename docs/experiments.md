# Experiments and decision rules

[Research plan](../RESEARCH.md) · [OCANNL contracts](ocannl.md)

Treat these as starting protocols. Use development seeds to settle learning
rates, thresholds, stream lengths and budget. Publish a versioned manifest
before inspecting the confirmation seeds. Keep generated input streams,
including those on which the method fails. A change made after seeing a test
answer starts a new exploratory series.

## E0 · Five small oracles

1. **A read that does too much.** Set a binary classifier's bare green logit
   to log(0.2/0.8), with the other logit zero. Add a fixed retrieval bonus
   log(99) − log(0.2/0.8). The target is green. The negative gradients on the
   bare logit for bare CE, assisted CE and the detached teacher term alone
   must be 0.8, 0.01 and 0.79. Together the last two recover 0.80. In fact,
   with a detached additive bonus and κ=1 the two gradients sum to the bare
   CE gradient for **every** target. Test that identity on multiclass
   examples too. If the runs differ with identical state and inputs, look
   for a gradient leak, clipping between terms, or a reduction error.
2. **An optimizer that remembers.** Start at θ=0. Apply vanilla momentum
   u ← 0.9 u + g, θ ← θ − 0.1 u with u=0. Feed a gradient of −1, then
   zeros. θ is 0.1 after the exposure, 0.19 after one blank step and
   1 − 0.9^(k+1) after k blanks. Resetting u immediately leaves θ at
   0.1. Plain SGD also stops there. Distinguish taking a zero-gradient
   step from skipping the optimizer entirely.
3. **A memory that cannot be consulted.** An exact-match reader on a stream
   with no focal key must log zero focal reads. Blocking the focal slot
   cannot change a single output. Inject the key once on a separate
   positive-control stream and require a hit and a changed assisted logit.
   The same fact makes R zero on every cue-free tape with exact keys.
4. **A forecast with a known answer.** Enumerate the drawer game in E3.
   Test the backup, trace and terminal convention by hand before measuring
   convergence. A behaviour with no coverage must be reported as such.
5. **A gate that delays.** Apply the selective rule with β=0.95 to one
   coordinate. Feed a gradient of −1, then zeros, and report movement in
   units of η. With the count at one the first step is 1, the second
   0.2373, and the blanks sum to 0.5127. With the count large and no
   history the first step is 0.0025 and the total 0.025641, of which
   9.75% is immediate. Ungated bias-corrected momentum totals 3.653 and
   1 in the two cases. A count kept per coordinate starts at one on the
   first nonzero gradient and advances on every update after it. It must
   reproduce the first case on a fresh row whatever the global count,
   and take no step before first use. These figures assume a unit
   gradient. Repeat the table at 1e-2, 1e-3 and 1e-4, where ε=1e-8
   shrinks the step. Just after a reset a gradient of 1e-4 takes half
   the SGD step.

The first check limits the claim we can make about teaching. A borrowed
answer can restore an attenuated gradient without improving on the bare
learner. Test κ=0.5 against the corresponding equal mixture of bare and assisted CE.
At κ=2 the gradient extrapolates beyond the bare one. Track its norm.
A stronger test uses a teacher on *unlabelled* queries where no ground-truth
CE term is available. Report that as rehearsal with cues.

## E1 · One exposure and a delay

### Stream construction

Use a typed event stream. A definition presents a key and reveals one of
eight colours. A probe presents only a key. Reserve disjoint keys for
development and confirmation. During familiarization, sample balanced
mappings on disposable keys, with random renaming per world. Make the
input format familiar without fixing a global answer. Use a fixed bank of
random symbol vectors or compositional key codes for fresh keys, and compare
with learned embeddings. Track how often the active components were trained.

This choice decides where the association can live. A learned private
row is touched by no distractor. Under plain SGD it cannot change during
the delay and nothing interferes with it. Fixed codes force the
association into shared weights, where both interference and
consolidation can act. Name fixed codes as the primary representation in
the manifest and report learned rows as a second series.

For a concrete pilot, assign 64 key IDs to familiarization, 32 to distractors,
16 to development and 16 to confirmation. Use separate tokens for colours,
instructions and boundaries. Familiarize on 4,096 events. First check that
the model can fit repeated definitions on development keys. Balance colours
and reject any distractor containing the focal key or an alias. Hold identical
copies at the last pre-exposure checkpoint.

For each trial pick fresh A and B, and different colours c and d. Randomize
their order and assignment. In one branch present A→c exactly once. In the
other present B→c instead. Both score A→c on a disposable copy. Repeat with
A and B interchanged on fresh forks. This matches the colour count and update
budget. An additional A→d fork tests whether the association changes sign.
The slot, target positions and masks have identical shapes in all arms.
Never feed the focal test answers back. Sample new pairs in independent
worlds, each restored to the common initial checkpoint.

Measure immediately after the exposure update, then after 1, 4, 16, 64,
256 and 1,024 distractor updates. Distinguish four delays.

- **Zero gradients.** Step the optimizer with all gradients explicitly
  zero. No state evolution, episode reads or new examples.
- **Unrelated labelled events.** Train as usual on the same balanced tape
  in every branch. Do not ask about A or B. An associative reader may
  retrieve the focal episode spontaneously. Keep its hit log.
- **Cued rehearsal.** Insert the focal cue without its answer at fixed
  positions in a separate tape. Perform a teacher-only update on those
  events. Match the extra steps with an uninformative cue and a shuffled
  teacher. This is a positive control for a possible mechanism.
- **Replay from the store.** Run the unrelated tape with one of the
  [replay schedules](../RESEARCH.md#replay-from-the-store). Start with
  one replay per event, which doubles the update count. The learner
  takes cue and value from its own slot. Nothing is added to the tape.

Cued rehearsal is driven by the experimenter and cannot establish
spontaneous consolidation. Store replay is driven by the learner. It
adds updates and no data. Compare both at equal update count with a
second presentation of the definition on the tape, which is another
exposure. Report that as a labelled upper reference with its extra data
recorded.

For replay the comparisons are these. Uniform against none gives the
gain per replay. Uniform against the permuted control removes the effect
of extra updates. Read-triggered against the yoked uniform draw, made
at the same recorded times, tests whether reading selects well. The
periodic uniform schedule differs in timing too and is a separate
comparison. Blocking focal reads under the
read-triggered schedule is the test of H2. Log every replayed slot. With
64 occupied slots a uniform schedule reaches the focal slot about four
times in 256 events. Record the realized count per world.

### Two different times to intervene

Fork **after** the exposure update. First use the same post-exposure learner
for all delay arms. At the end of each delay fork again for each probe.

| During the delay | What the comparison identifies |
|---|---|
| All stores available | Natural trajectory for this implementation |
| Focal reads blocked, remaining slots ranked again | Dependence on consulting this episode |
| Unrelated slot blocked instead | Perturbation from removing one candidate |
| All episodic reads off | Dependence on the store as a whole |
| Recurrent state cleared once at the fork | Carry from the exposure |
| Moments cleared once at the fork | Delayed steps from an earlier gradient |
| Prediction traces cleared once, when present | Sensitivity to subsequent errors on eligible features |
| Weight writes disabled, including decay | A negative control for the weights-only score |

Keep the slot occupied when masking it. Hold writes and evictions fixed for
the first isolation test. In a separate run let retention adapt, and call
that the total effect including changed future writes. Apply identical
interventions to the control exposure, including masking the corresponding
B slot. For a clean test of the immediate effect, measure the difference
in pre-update loss with and without each retrieved slot on the same
state. A correlation between naturally occurring hits and later recall
cannot substitute for a randomized fork. Cross focal masking with moment
reset, then with recurrent reset. Expand the factorial only if needed.

Probe the same cue from four starting conditions: intact, recurrent carry
only, episodic store only, and neither. All retain the weights. The last
condition starts from canonical zero state and an empty ring. Disable
updates, histories of gradients and persistent read statistics in all four.
For the strictest test, load just the parameter values into a clean evaluator
and compare with the cleared path. Probe order must not affect answers or
the next training event. These interventions can interact. Their effects
need not add.

### Where the gain comes from

Before running the full panel, attribute the change update by update, in
the manner of [TracIn](https://arxiv.org/abs/2002.08484). At each delay
update j, on a disposable copy holding the parameters before the update,
compute the gradient of the strict probe score log p(A=c). Take its
inner product with the parameter change actually applied.

```text
a_j   = dot(grad log p(A=c | θ_j), θ_{j+1} − θ_j)
T(k)  = sum of a_j over every update before checkpoint k, exposed minus control
```

Checkpoint k follows k distractor events. Sum every parameter update a
branch applied before it, replays included, and subtract the branches
afterwards. With one replay per event that is 2k updates. Branches under
read-triggered replay can differ in count. T approximates the change in
the advantage to first order. Report the
residual G − T and distrust the attribution where it is large. Split T
by source: the optimizer tail carried from the exposure, each kind of
tape event, each replay and each read. Under momentum, separate the part
of an update due to the stored moment from the part due to the fresh
gradient. Run this on eight worlds per seed. It costs one backward pass
per update and probe. It says where to fork. It does not replace a
randomized fork.

### Primary numbers

Use log probabilities in nats from a stable log-softmax. For a delay arm D,
define the paired weights-only advantage and its change.

```text
A_D(k) = mean[log p(A=c | exposed, D, k) - log p(A=c | control, D, k)]
G_D(k) = A_D(k) - A_D(0)
R(k)   = G_intact_delay(k) - G_blocked_delay(k)
```

Preselect k=256 as the primary delay. Plot the full curves, both raw log
probabilities, top-1 accuracy and the rank of c. A widening gap caused only
by a falling control is relative protection. Require an absolute improvement
on exposed items as well as positive G to describe *strengthening*.
Report a positive R as evidence for dependence on availability during the
delay. Inspect hit times and effects on subsequent errors before attributing
it to teaching. A gain at k=0 alone shows acquisition.

A sharper readout can raise both quantities with the association
unchanged. Compute the same contrasts on a normalized margin. Take the
logit of c minus the mean of the other colour logits. Divide by the
standard deviation of colour logits over the confirmation keys never
shown in that world, probed at the same step. Require a positive G on
this margin as well. Otherwise report sharpening.

Size the effect before measuring its change. One clipped SGD step lowers
the loss on its own example by about η times the gradient norm, near
0.01 nats at η=0.01 against a chance level of log 8 = 2.08. The pairing
then removes the share due to colour bias. Compute the expected A(0) on
the oracle. If the development A(0) does not stand clear of its spread
across seeds, choose a larger exposure step on development seeds. A
delayed change in an association that was never measurably acquired
cannot be interpreted.

Start with three development seeds and eight paired worlds per seed. For a
confirmation run budget 64 independent training seeds and 32 paired worlds
per seed. Seeds of the pilot model are cheap. Raise the count if the
development variance asks for it. Average directions and worlds within
each seed. Report the seed-level paired differences and a t interval on
them, which targets the mean. R can be zero in most seeds and skewed in
the few that retrieve the focal episode. Report the number of seeds with
any focal read. Below 16 of 64, report insufficient retrieval and give
no interval for R. H2 is then untested. At 16 or more, show beside the t
interval a percentile bootstrap of the mean over seeds, with 10,000
draws and a recorded analysis seed. It is defined for every resample,
all-zero ones included. Label it descriptive. A sign-flip test
assumes differences symmetric about zero. Use it only for the sharp null
that the intervention changes nothing in any seed, which is what the
arms with inert reads predict. If seeds
share a trained checkpoint, treat
that checkpoint as a cluster and say how many independent trainings remain.
Repeated probes of one model do not increase that count.

The two planned contrasts are G at 256 on the unrelated tape with no
replay, and R at 256 under read-triggered replay. Give simultaneous 97.5%
marginal intervals for those two and label other intervals descriptive.
Fix a smallest effect of interest δ in the manifest before confirmation,
as a fraction of the development A(0). Start with one quarter. Report a
null only when the interval lies inside ±δ. An interval that spans zero
and reaches past δ leaves the direction unresolved. Use development
variance to budget a larger study if needed.

Run the pilot in stages. Begin with SGD and momentum on the two exposure
branches and strict probes. Include the zero-gradient and no-write controls.
Add the learned reader before testing spontaneous retrieval. Only finalists
get the full intervention panel. Count optimizer steps and tokens separately.
Hold the number of exposures constant for scientific comparisons, and report
a second comparison at equal wall time for methods with extra passes.

## E2 · What the learner can do with a fact

**Composition and revision.** Teach an operator such as *twice* on other
words. Ask for *twice A* after introducing A→green in a separate phase.
Encode a response as two successive colour tokens, conditioning the second
on the model's first output for exact match. Also report per-position losses
under correct prefixes. Include a second operator, e.g. *swap* on a pair,
so always repeating the first colour fails. Hold out argument–operator
pairs, reverse introduction order, and vary the gap. Test primitive recall
separately. Redefine A→red, then probe A, untouched neighbours and their
compositions. Report new-answer probability, obsolete-answer probability,
and collateral loss against an unchanged-definition branch. Vary key overlap.
A high score on the new definition alone says nothing about the old ones.

**Clocks.** Keep event order fixed. Stretch predictable filler runs by
1×, 8× and 64×. Insert either an informative switch or equally surprising
irrelevant noise. Compare equal-width cells, fixed per-layer rates, the
surprise clock, the excess-surprise clock and a rate-matched random
schedule independent of the current cue. Use two kinds of informative
switch. One violates a confident forecast. The other is a draw the model
expects to be uncertain, such as one of eight equally likely colours.
Raw surprise should fire on the noise and excess surprise should miss
the second switch. Record both failures. Match rates using development
data only. On stretched filler the excess-surprise clock may not reach
1/4 or 1/16 for any constant. Check that before the comparison. Then
rematch all clocks to the largest common rate or report the arm as
unmatched. Record realized
rates by event type, cumulative updates, retention versus elapsed bytes and
versus relevant events. Regressing on the test trajectory to choose a clock
would leak the answer. A time-shuffled clock is a diagnostic on logged
streams only.

**Clock source versus cell.** Cross the ordinary slow GRU and the
[affine slow cell](../RESEARCH.md#can-the-slow-layers-listen-to-the-fast-one)
with surprise from either the fast layer alone or the full recurrent
hierarchy. Train both predictors in all four arms with identical loss
weights and block length. Use predictions made before observing the
symbol, with no episodic input. Start all four with explicit unrolls.
Only the affine cell with fast-only surprise qualifies for the proposed
layerwise scan. Compare that implementation to its own unroll first.

Include a repeated pattern whose next symbol depends on a distant cue.
Log steps where the fast predictor is surprised and the full predictor
is accurate, and the converse. Measure how much each clock advances
there and test later recall of the cue. If the two predictors rarely
disagree, this stream cannot distinguish the clocks. Report the comparison
at equal width and record parameter counts. Time the two implementations
of the same cell separately from the comparison of scientific outcomes.

**Credit horizon.** On the affine cell compare the 8-step unroll with the
[exact trace](../RESEARCH.md#credit-beyond-the-block) at equal block
length. First require the trace gradient to equal a 16-step unroll at
frozen weights with the same cuts, the gradient stopped where each
layer's state enters the layer above. Give the 8-step baseline those
cuts too, so the two arms differ in horizon alone. Then place the cue
4, 32 and 256 steps before its use, among noise symbols as surprising
as the cue.
Measure the learned gate on cue and on noise, and later recall. Report
staleness as the angle between the online trace gradient and the
frozen-weight gradient. If the gate separates cue from noise only with
the trace, the clock comparison above was limited by credit and not by
the clock.

**Storage.** Sweep 16, 64 and 256 slots under 1× and 4× capacity pressure.
Measure hit rate, incorrect reads, survival, predictive gain per hit and
weights-only transfer. Re-rank under freshly encoded keys on a probe copy.
Compare stored versus fresh ranks by age, with a frozen-encoder control.
For any learned eviction policy compare to FIFO at equal capacity. A policy
that forgets rare but important exceptions should fail the rare-cue subset.

## E3 · The drawer and the alternative action

Use two independent binary variables. A visible mark m is red or blue.
The hidden workshop convention b reverses the mapping between marks and
handles. With red=0, blue=1, left=0 and right=1, the correct handle is
m XOR b. Hold b fixed within a workshop. In a new workshop give one
calibration trial with a known mark, chosen handle and success bit. This
identifies b. Replay that observable calibration prefix at each episode
start for the tabular and frozen-feature comparison. In the transfer arm
give it once per workshop and measure retention separately. Evaluate on new drawer IDs. Randomize IDs independently of m
and b. Reversing b creates a controlled change of regime.

Each evaluation episode has two decisions and a terminal outcome.

1. Observe the mark and choose **inspect** or **skip**. Inspection leaves
   the mark visible at the second decision and costs one inspection.
   Skipping hides it. Insert a controllable number of neutral observations.
2. Choose **left** or **right**, then observe success and terminate.
   No policy gets the hidden bit as input. The evaluator may use it.

Log both behaviour probabilities and the observations the actor could see.
Start with uniform random actions. Collect 10,000 episodes per seed with
balanced workshops. Later make the preferred action probability 0.9, then
1 as a deliberate support failure. Store the behaviour probability vector
at each decision. Ignore forced observations in action ratios. Use γ=1
until termination and two separate cumulants, terminal success and the
inspection count. Use λ in {0, 0.5, 1} and tune step sizes only on development
worlds. Each head conditions on a first action and a fixed continuation.
First compare always-left and always-right. Add a policy that chooses the
correct handle using the calibration and the currently visible mark, and
flips a fair coin when the mark is hidden. Its decision rule uses a fixed
observable history. Supply the same history to the reference solver.

For that last policy the expected (success, inspections) from inspect is
(1,1), and from skip is (0.5,0). A utility of success minus cost times
inspections switches preference at cost 0.5. Verify by exhaustive branching.
A policy that remembers the mark can achieve (1,0) by skipping. Do not use
the memoryless policy's value as the optimal value of a remembering agent.
For the tabular reference include the calibrated convention, mark, phase
and inspection result in the history state. Compute every answer by backward
induction. Branch simulator copies for evaluation only. Never insert the
unobserved branch into the training log.

Compare exact tables, a tabular GQ learner, linear heads on frozen recurrent
features, and then heads on moving features. Test correctness of a one-step
update and convergence on supported pairs separately. For a scalar terminal example let x=1,
θ=0.2, w=0.1, old trace zero, c=1, α=0.1 and α_w=0.2. Then δ=0.8,
the new θ is 0.28 and the new w is 0.24. For a nonterminal trace with
x=1, previous trace 2, γ=1, λ=0.5 and ρ=2, e must be 3. Setting ρ
to zero returns e to 1. Report error against
the oracle per question and action, Brier score for terminal success, trace
norm and visitation counts. On a no-coverage log, flag the unsupported
target even when a shared feature gives an attractive guess.

For the transfer test keep a library of fixed policies. Hold the forecasts
fixed and change the cost from 0.2 to 0.8. Choose the policy with highest
predicted utility. Report first-episode regret relative to the best policy
in that library, then cumulative regret over 100 episodes. Compare a scalar
critic trained at the old cost and a matched number of heads predicting
the behaviour policy's outcomes. Hold data, feature dimension and training
budget fixed. Add an explicit remembered-mark policy only in a second library
and recompute the oracle. To test the representation itself, exchange
recurrent states between histories with opposite marks and identical final
observations. Check whether handle forecasts follow the exchanged mark.

With exact forecasts the bank ranks policies correctly at any cost. The
critic loses only where the best policy changes. Verify by enumeration
that the first library has a strict reversal between costs 0.2 and 0.8.
The remembered-mark library has none, since skipping gives (1,0) at
both costs. Use it as a control in which the critic should not lose.
Choose the policy at the start of the episode, after the calibration and
before the mark. Give the critic the same boundary. A selector that sees
the mark can pick the fixed handle that is correct and skip, scoring 1 at
both costs. That case has no reversal either and belongs with the
control. Three further comparisons put H4 at risk.

- **Outside the span.** The calibration and the mark fix the correct
  handle, and the first action fixes the inspection count. Any outcome
  that is a function of success and the conditioning history is
  therefore computable from the existing forecasts. That includes which
  handle was pulled. A goal outside the span needs an outcome with
  randomness of its own. From the start, let each pull make a noise with
  probability q_L or q_R by handle, fixed per seed, unequal, and logged
  as an observation that no head predicts. After the change charge w for
  a noise. The oracle values are 0.5 − w q_L for always-left, 0.5 − w q_R
  for always-right and 1 − cost − w (q_L + q_R)/2 for inspecting and
  choosing correctly. Give every learner the old log and no new
  episodes. The bank adds a noise question trained off-policy from the
  log. The critic is retrained on the log with rewards relabelled.
  Report the ranking each gives before retraining and the updates each
  needs to reach the oracle ranking. The bank has no advantage here
  until that count shows one.
- **A critic that catches up.** Let the scalar critic keep learning after
  the cost changes. Report the episodes it needs to reach the bank's
  regret.
- **A learned model.** Fit a tabular one-step model to the same log and
  solve it by backward induction at the new cost. In a two-step game it
  should match the oracle wherever the log has support. Compare the bank
  to it on data and compute, and say so if the game is too short to
  separate them.

**An invented question.** For each head, log its outcome on consecutive
activations within a workshop. Flag a head whose success rate is near one
half overall and whose consecutive outcomes agree far more often than
chance. For "red, left" the two numbers are one half and one. Spawn a
question whose cumulant is the success bit at that schema's next
activation, terminating there. Let its error alone train the encoder.
Rerun the state exchange with opposite conventions. Measure the "blue,
left" and "red, right" heads on the new state. Compare an encoder of
equal size trained on the scalar task value. As a control spawn the same
question from "left with the mark hidden", whose outcome is a fresh coin
at every activation. The detector should reject it.

## E4 · A real byte stream

After passing the small controls, select redistributable English and Finnish
fiction. Record edition, licence, download URL, raw and normalized hashes.
Deduplicate near-identical passages across splits and hold out entire works
and authors. Remove headers, keep UTF-8 boundaries intact, and document
normalization. Start with an English-trained checkpoint. Fork to equal byte
budgets of Finnish, fresh English, shuffled Finnish bytes and no updates.
A pilot uses 1 MiB per adaptation arm, then another 1 MiB of English.
Include a byte unigram and a short n-gram baseline. Use the same frozen
held-out samples for every arm. Updating on the stream being scored is
[dynamic evaluation](https://arxiv.org/abs/1709.07432). Its plain SGD
form is the baseline a store, clock or selective rule has to beat.

Score before updating on the stream, then evaluate frozen fresh copies on
unseen Finnish and English. Report bits per byte, the summed negative log
base two probability divided by bytes scored. Report absolute and relative
changes with both denominators. Reset carry and store at work boundaries.
For a stricter test, run the same fixed short prefixes independently and
disable episodic writes. Show retained English alongside Finnish adaptation
and the return to English. These are our metrics. Constructor's 21% figure
does not specify a matching denominator. Do not treat it as a target score.

## Minimal run to schedule first

Run E0, then one paired seed on the float64 reference with width 64,
exact keys, a fixed bonus of 4 logits and 64 slots. Use a single
labelled event per update and no dropout. Try SGD at 0.01 on
development data and momentum 0.9 at 0.001 as a first steady-gradient
scale match. Save a pre-exposure
checkpoint after familiarization. Generate the A→c and B→c forks and run
each for 256 events under zero gradients and unrelated tape. Log strict
probe scores at every specified delay up to 256. Re-run with the momentum
reset. This smoke run should produce a table even if all benefits vanish.
Tune only on development seeds. A confirmation run requires the longer
delays and seed panel above.

For a budget estimate, the two directions, two exposure branches, 64
seeds and 32 worlds give 8,192 trajectories per delay treatment. At 1,024
distractors that is 8,388,608 distractor updates excluding probes,
replays, attribution passes, familiarization and any separate A→d
controls. Reuse the prefixes by
snapshotting at the specified delays. Divide by measured updates per
second and add measured restore and evaluation time.

## Record for every result

Save a run manifest, event generator and input hashes, checkpoint hashes,
per-probe records and a script that regenerates tables. Include rejected
runs and the reason for each rejection. Summarize peak device and host
memory, compilation and warmup, steady-state tokens and updates per second,
checkpoint time and bytes, plus measured training and evaluation time.
Estimate a confirmation budget from a pilot before launching it. A wall
clock comparison must name the host, device, backend and precision.
