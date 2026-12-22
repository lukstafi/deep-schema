# DeepSchema · What survives the lookup?

Research plan, 22 December 2026 · [Experiments](docs/experiments.md) · [OCANNL](docs/ocannl.md)

An agent sees a red mark on a drawer. Later, out of sight of the mark, it can
predict which handle will open the drawer. Perhaps it retrieved the observation.
Perhaps its recurrent state still carries the colour. Perhaps the agent learned
a regularity about marked drawers. We can clear the first two stores, show the mark on a new drawer
and see whether the agent can apply the regularity. We can also ask what would happen if the agent
pulled the *other* handle, and try both on copies of the world.

Build the smallest learner on which these explanations can be separated.
The first study replaces drawers with invented words. It needs no
exploration policy, language corpus or robot. The second restores action and
the original DeepSchema question about off-policy predictions. A byte stream
then tests how much survives outside a world we designed.

## Scope and provenance

[Constructor's CLA-1](https://constructoragi.com/cla-1) reports online changes
to core weights, recurrent layers paced by surprise, episodic recall, short
temporal credit assignment and selective updates. Its Figure 6 reports
improving recall after one exposure while the model reads unrelated text,
tested with recurrent and episodic memory cleared. It leaves open when those
stores were available during the delay, how recall was scored, and how the
updates were computed. Reproduce a **qualitative effect** and identify a
mechanism that suffices for it. Even success will not identify Constructor's
implementation. All formulas and sizes below are DeepSchema design choices.

[Link](https://constructoragi.com/papers/link-technical-report.pdf) is a
separate experiment on Qwen3.5-9B. Sections 4 and 6.6 motivate training a
reader first by imitation and later by the consequences of its choices.
Link's cache grows with the log, and its weights are frozen at evaluation.
We have no evidence that CLA-1 uses Link. A large sparse attention system is
outside the first build.

The distinctive commitment of [the original project](https://github.com/lukstafi/deep-schema/tree/d4c3201e72e122b228627065a26ab91af040bf69)
is to learn predictions about several ways of behaving from a single stream.
[Drescher's schemas](https://lukstafi.github.io/notes/drescher-made-up-minds.html)
suggest what to predict. Context, action and consequence become features,
a policy or first action, and an observable outcome with a stopping rule.
A recurrent state may come to represent a hidden condition like a latch.
We will test that separately from the accuracy of the predictions it supports.

## Claims to try to break

| Claim | Decisive comparison | What would change the plan |
|---|---|---|
| H1. Further experience can strengthen a single association in the weights. | Change in the exposed versus matched unexposed advantage, immediately and after a cue-free delay. Probe with weights alone. | If only the intact learner gains, study access and report no durable gain. |
| H2. Reading the episode contributes to that change. | Block just its reads after exposure. Cross the intervention with resets of optimizer state and recurrent carry. | If resetting momentum explains it, treat delayed gain as continued optimization. If recall hurts, test the teaching intervention below. |
| H3. Surprise allocates slow state better than elapsed time. | Hold the mean update rate fixed and change which events advance the upper layers. | Keep fixed clocks if the benefit disappears on rate matching or unpredictable noise. |
| H4. Predicting alternative actions improves decisions when the goal changes. | On identical logs, compare a bank of forecasts to a single task value, an equal-size predictive control and an exact simulator. | Separate coverage failure, representation failure and bad off-policy estimation before scaling. |

H1 and H2 are separable. One can get a gain without recall, or a substantial
benefit from recall that merely slows forgetting. A negative answer to either
is useful enough to publish with the stream, controls and checkpoints.

## A learner in layers

### Start with the small end

| Build | Inputs | Core | Episodic capacity | Update interval |
|---|---|---|---|---|
| Oracle | one key, two labels | one logit, scalar SGD | one fixed offset | one labelled event |
| Pilot | synthetic symbols, vocabulary at most 256 | one width-64 gated cell, 64-wide embeddings | 64 slots | one event |
| Hierarchy | same streams, then action and observation symbols | three width-256 gated cells | 256 slots | one event or an explicit 8-step block |
| Scale check | raw bytes | three cells, width 256 then 512 | 256 then 1,024 slots | 8 or 32 steps |

Start with batch size one. Later batches contain independent lanes with
private state and memory. A shared parameter update mixes lanes. Use independent
model replicas for paired exposure controls so a gradient from the exposed
lane cannot reach its control.

Use GRU cells with a single bias per gate and width-matched inputs. For
vocabulary V, width d and depth L, an embedding, the cells and an untied
linear readout of all layers use
`V*d + 3*L*(2*d*d+d) + V*(L*d+1)` parameters. At V=256 the pilot
has 57,792 parameters. At depth three the larger models are about 1.44M
and 5.25M before auxiliary heads. Log actual trainable and frozen counts,
slot bytes, gradients, optimizer state and peak working memory separately.
Increase width only after measuring a bottleneck in learning or capacity.

### Causal update order

For a symbol stream, score `x[t]` from the state after `x[t-1]`. A single event
in the pilot can be a key with an observed label. In the action experiment,
consume the action before predicting its consequence. A query cannot use
the answer as input.

1. From the current state compute bare logits z and a retrieval query. Read
   only previously committed slots. Compute assisted logits z+r. Record both
   predictions **before** seeing the target.
2. Reveal the target. Score the two predictions, measure surprise and
   construct the training losses. A label supplied only to an evaluator
   never enters this step.
3. Consume the observation and update the recurrent layers from bottom to top.
   Use the pre-update parameters throughout the block. Store detached copies
   of eligible keys and values only after scoring the event.
4. At the boundary, differentiate the mean loss over valid predictions.
   Clip the global gradient norm at 1 for the first comparison. Apply one
   update, carry the numeric recurrent state forward, and cut its gradient
   history. Keep the state produced by the old weights. Record the resulting
   one-block lag. Snapshot only at committed boundaries.
5. A probe starts from a disposable copy. It can read the prompt and build
   fresh state. It cannot change parameters, optimizer statistics, episode
   retention scores or the training stream's random generators.

For a one-event training example, build the query representation from the
key **inside** the differentiated step, then predict the label, then consume
it. For a byte block, consume `x[t]` and predict `x[t+1]` within the same graph.
Carry the boundary token exactly once. Check with a hand-enumerated stream.
This avoids cutting the only gradient path into the cell at unroll length one.

### Three time scales

Use ordinary GRU updates in the first layer. For each higher layer compute
a candidate u from the new lower state and its own old state h. Interpolate
with a scalar per layer and lane. The following is a first testable clock.

```text
s[t]      = min(8, -log p_bare(x[t] | past))          # nats, detached
a[l,t]    = 1 - exp(-c[l] * s[t])
h[l,t]    = (1 - a[l,t]) * h[l,t-1] + a[l,t] * u[l,t]
```

Calibrate c on development streams for mean rates 1/4 and 1/16. Freeze
them before testing. Compute surprise from the forecast made before the
observed symbol, never from its own updated state. Use a fixed start clock
where no forecast exists. An assisted-surprise arm asks whether a good
lookup suppresses the very clock that would have registered the event.
Soft interpolation spends the same cell computation on predictable input.
Measure retention separately from throughput. Hard skipping is a later
engineering experiment.

### Can the slow layers listen to the fast one?

The full predictor reads every layer. Its surprise at t therefore depends
on the slow state at t−1. Try a second clock driven by a next-symbol
forecast from the fast layer alone. It asks a different question. Should
a slow layer advance when the fast layer is surprised, even if the slow
layer already knows what comes next?

Make this the first slow-layer alternative at M3. Keep the ordinary fast
GRU. For each higher layer, let x be the completed lower trajectory and
let a be the detached clock above. Use a candidate and a gate computed
from x alone. All products between vectors below are elementwise.

```text
u[t] = tanh(W x[t] + b)             g[t] = sigmoid(V x[t] + c)
d[t] = a[t] g[t]
h[t] = (1 − d[t]) h[t−1] + d[t] u[t]
```

Within a block of fixed weights the fast forecast at t−1 and the observed
symbol at t determine the clock. Compute the fast trajectory first, then
each slow trajectory in turn. This is the affine case of
[OCANNL #952](https://github.com/ahrefs/ocannl/issues/952). The existing
GRU size estimates apply to the reference model. Count the two input
projections and auxiliary fast predictor separately for this alternative.
Keep the final all-layer readout in both models. Compare the two clock
sources **on the same slow cell** before comparing cells.

Start with an explicit unroll. The [OCANNL plan](docs/ocannl.md#the-first-recurrence-to-compile)
gives the equivalent scan and its backward test. Neither a scan nor
blockwise training is needed for one-exposure forks.

### Episodic memory and teaching

The first store is an OCaml ring with exact symbolic keys, a categorical
value, an episode ID, insertion step and validity bit. The generator marks a
definition as writable. This is an oracle for the availability of a lookup.
Keep it separate in every table from a learner that decides what to store.
Log evictions. Reserve space for the focal episode during the causal test,
with the same reservation in every arm. Remove that privilege for capacity
tests.

Next use a normalized detached hidden vector as key, a copy of the observed
target as value and cosine similarity for ranking. Break ties by slot ID.
Start with top 1, reject below a development threshold and return zero for
an empty read. Add a bounded logit bonus to the selected class. Then compare
top 4 with normalized weights and a mixture of values. Keep fixed keys
as an alternative and re-encode saved raw cues on a diagnostic copy to
measure [representational drift](https://lukstafi.github.io/notes/how-llms-could-place-explicit-memories.html#staleness-returns).
Never let the re-encoding control see extra labels. For bytes, store selected
prefix states with the next byte, moving to spans only if next-byte value
is demonstrated. Compare FIFO to eviction by a decayed sum of past loss
reductions on later reads, with a grace period for new slots. Charge both
the bare and assisted passes.

Use these objectives, with p = softmax(z), q = softmax(z+r), and y the label.

| Arm | What updates the shared core |
|---|---|
| Bare | CE(y,p) |
| Assisted | CE(y,q) with detached r |
| Taught | CE(y,q) + κ CE(stop(q),p) |
| Extra supervision control | CE(y,q) + κ CE(y,p) |

Set κ to 1 on actual hits and 0 on misses for the first correctness check.
With detached r the gradient on z is (q − y) + (p − q) = p − y for one-hot
y. **The taught and bare arms then agree exactly in gradient** on the
same inputs. Use this as an oracle before trying teacher-only rehearsal
on unlabelled cues or varying κ. See [E0](docs/experiments.md). The teacher and pupil see the
same pre-update parameters. No gradient goes into the teacher target.
CE(stop(q),p) and forward KL have the same pupil gradient. Match the
additional loss weight and account for work in the control. In particular,
a confidently wrong memory can teach an error. Test contradictory definitions
and log the sign of the teacher's advantage. The pilot read affects logits
alone, so computing the pupil is cheap. Feeding recall into the recurrence
would let earlier reads contaminate a supposedly bare pupil. That extension
requires an independent bare trajectory.

### What keeps changing after exposure?

Use plain SGD first, momentum second, and only then a candidate selective
rule. For each coordinate of the clipped gradient g, start m and v at zero.

```text
m = β m + (1-β) g                  v = β v + (1-β) g²
M = m / (1-β^n)                    V = v / (1-β^n)
a = M² / (V + ε)
θ = θ - η a M
```

Use β=0.95, ε=1e-8 and n counting updates since the last reset. This
dimensionless consistency score lies between zero and one in exact arithmetic.
Alternating signs cancel. A single nonzero gradient can give a large first
step and a tail of further steps even on zero gradients. It is no confidence
test. Compare against ungated bias-corrected momentum, a gate on the
*current* gradient instead of M, and a scalar step-size control matched on
development update norms. Reset m, v and n together on the relevant forks.
Track drift and the norm of each update relative to the parameter norm.
Do not add weight decay or an adaptive schedule until these tails are understood.

Short backpropagation trains the core. Begin temporal eligibility traces
only on linear prediction heads. An optimizer moment carries an old gradient
forward. A trace lets a **new** error act on old features. A delayed cue with
the outcome withheld distinguishes them. Full recurrent Jacobians are outside
the initial budget.

### Action-conditional predictions

Each question specifies an observed cumulant c, continuation γ, target
policy π and features φ(s,a). A head predicts the sum of future cumulants
after taking a specified first action and following π thereafter. Begin
with tabular features and fixed policies, then frozen recurrent features
crossed with the action. Fit separate linear GQ(λ) heads on the same
behaviour stream. Follow the [GQ quick reference, equations 1–6](https://sites.ualberta.ca/~amw8/GQ.pdf)
with unit interest. For each logged transition, compute all right-hand
sides from the old weights θ and auxiliary weights w.

```text
x = φ(s,a)                         x' = sum_b π(b|s') φ(s',b)
ρ = π(a|s) / μ(a|s)                e = x + γ(s) λ ρ e_previous
δ = c + γ(s') dot(θ,x') - dot(θ,x)
θ_next = θ + α [δ e - γ(s') (1-λ) dot(w,e) x']
w_next = w + α_w [δ e - dot(w,x) x]
```

Zero e at episode start and set γ(s') to zero at termination. Log the
probability μ assigned to the actual action when it was sampled. At λ=0
the trace is x. A zero ratio cuts the inherited trace, leaving the observed
first action available to train its own value. Refuse unsupported policy
comparisons. Monitor ratio tails, feature norms and both weight norms.
Keep the first implementation in plain OCaml using float64 arrays.

A separate on-policy baseline credits an action by the change in predicted
goal probability, with the actual outcome replacing the final forecast.
This reproduces the *form* of CLA-1's stated credit on an undiscounted task.
Only after prediction works, try a softmax actor with detached advantage and
an exploration floor. Keep that stream separate from fixed-log comparisons.
Unfreeze the encoder in a later arm and measure how fast a head goes stale.
The fixed-feature analysis of [Maei and Sutton](https://doi.org/10.2991/agi.2010.22)
does not carry over automatically to a moving representation.

## Build order and decisions

| Milestone | Deliverable and exit test | If it fails |
|---|---|---|
| M0 · Oracles | Pure OCaml stream generator, scalar lookup test, exact drawer solver and split-run replay. Negative controls in [the protocols](docs/experiments.md) fail as designed. | Fix the measurement before fitting a network. |
| M1 · One event | Width-64 OCANNL learner, SGD and momentum, exact-key ring, full-state forks. Match the scalar reference and reproduce an uninterrupted CPU continuation. | Reduce to one materialized update and compare every state field. |
| M2 · Delayed recall | Signed one-exposure curves, blocked-read and reset interventions, plus a positive retrieval control. Report nulls. | If no spontaneous reads occur, separate forced rehearsal from the cue-free result. |
| M3 · Learned access | Cross slow cell and clock source in E2. Check the affine unroll against #952 when available. Compare lookup and teaching under composition, revision and drift. | Retain the simplest adequate design. Document the cost of each addition. |
| M4 · Predictions | Exact and learned forecasts, missing-support refusal, goal-switch regret. The tabular arm can start after M0. | Fix coverage or features before adding an actor. |
| M5 · Bytes | Streamed held-out prediction and retention at a measured compute budget. | Reduce block length or capacity and report the binding limit. |

M0–M2 form a complete first study. M4 can proceed even with a null H1.
The scaling decision depends on error analysis, memory and measured
steps per second. Defer video, physical control, distributed training,
and an implementation of Link until a smaller study needs one of them.

## Reading alongside the experiments

- [Where Experience Goes](https://lukstafi.github.io/notes/where-experience-goes.html#a-ladder-of-stores) separates the lifetimes of the stores. [Who Teaches the Weights?](https://lukstafi.github.io/notes/who-teaches-the-weights.html#the-model-with-privileged-context-as-teacher) motivates the bare pupil.
- [Learning About What You Do Not Do](https://lukstafi.github.io/notes/learning-about-what-you-do-not-do.html#questions-and-answers) connects the original project to [Horde](http://incompleteideas.net/papers/horde-aamas-11.pdf). [How Can a Reward Train a Neural Network?](https://lukstafi.github.io/notes/how-can-a-reward-train-a-neural-network.html#learning-values-from-experience) explains why an action can receive credit before a goal is met.
- [Filling the Stores](https://lukstafi.github.io/notes/filling-the-stores.html#selectors-cannot-learn-through-top-k) explains the problem of training a discrete reader. [How LLMs Could Place Explicit Memories](https://lukstafi.github.io/notes/how-llms-could-place-explicit-memories.html#consolidation) distinguishes saving a lookup from acquiring a representation.
