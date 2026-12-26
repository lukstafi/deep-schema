# What DeepSchema needs from OCANNL

[Research plan](../RESEARCH.md) · [Experiment protocols](experiments.md)

The development checkout is **`~/ocannl-staging`**. Its `origin` is
[lukstafi/ocannl-staging](https://github.com/lukstafi/ocannl-staging).
The interface survey below is pinned to
[7d33157e7a7636bf67bd274af4b34841b890f13e](https://github.com/lukstafi/ocannl-staging/tree/7d33157e7a7636bf67bd274af4b34841b890f13e)
on 22 December 2026. Record the actual revision used in each run.
The [CPU parity check](#cpu-parity-check) below uses a later revision.

**No OCANNL change is a prerequisite for the study.** Milestones M0 to
M4 run on a float64 reference in plain OCaml. The learner there is a
few hundred linear heads and recurrences small enough to write by hand.
Results do not wait on a compiler feature or a checkpoint format.

Exercising OCANNL as a stateful consumer is a second goal, M5. It
proceeds in parallel as a parity track against the reference. The
workload is unusual for a tensor compiler in three ways, and each is a
test worth having.

- **An update that is not the gradient of a loss.** GQ(λ) moves two
  weight vectors from a temporal-difference error and a trace.
- **State carried across steps with no unroll.** The trace cell keeps a
  sensitivity the shape of its weights and updates it at every step.
- **Batch size one, an update per step.** Nothing is amortized over a
  minibatch.

The highest-priority pending OCANNL feature for this is
[#952](https://github.com/ahrefs/ocannl/issues/952), the proposed user-facing
semiring recurrence. It is open in the undated v1.4 milestone as of this
survey. M5 can supply a small consumer and a gradient oracle before the
feature lands.

## Boundary between the projects

DeepSchema owns the worlds, their exact filters, the questions, the
creation tests, items, traces, the numerical reference and scoring.
OCANNL owns differentiable tensor expressions, compilation, persistent
numeric buffers, backend execution and device checkpointing. Start with
the pure OCaml reference and one CPU backend. Add Metal once parity and
gradients pass. Add other backends only to answer a portability or
performance question.

Build DeepSchema as a separate Dune project. Install both OCANNL packages
from one staging revision under a private prefix. The public library is
`neural_nets_lib`
(module `Ocannl`), with `neural_nets_lib.ppx_ocannl` for the syntax
extensions. Link `arrayjit.ir` and `arrayjit.context` when using their modules
directly. Keep backend registration and PPX dependencies explicit. Check
[lib/dune](https://github.com/lukstafi/ocannl-staging/blob/7d33157e7a7636bf67bd274af4b34841b890f13e/lib/dune), [tensor/dune](https://github.com/lukstafi/ocannl-staging/blob/7d33157e7a7636bf67bd274af4b34841b890f13e/tensor/dune) and
[test/training/dune](https://github.com/lukstafi/ocannl-staging/blob/7d33157e7a7636bf67bd274af4b34841b890f13e/test/training/dune) for the distinction between
internal and installed names. Do not copy OCANNL's in-tree test framework
into the application.

## CPU parity check

The [compiled routines](../compiled/) run on OCANNL's C CPU backend
(`cc`) with double precision for values and gradients. They use
[83915771719168535c6c7f5ecae8c227fe1457b1](https://github.com/lukstafi/ocannl-staging/tree/83915771719168535c6c7f5ecae8c227fe1457b1).
The ordinary build and tests need no OCANNL. With a C compiler and
the staging build dependencies available in your switch, run these
commands from the DeepSchema root. The install goes into a fresh
directory outside both projects.

```bash
work=$(mktemp -d)
git clone --no-checkout https://github.com/lukstafi/ocannl-staging.git "$work/ocannl" &&
(
  cd "$work/ocannl" &&
  git checkout 83915771719168535c6c7f5ecae8c227fe1457b1 &&
  opam exec -- dune build -j 8 -p arrayjit,neural_nets_lib @install &&
  opam exec -- dune install -p arrayjit,neural_nets_lib --prefix "$work/prefix"
) &&
OCAMLPATH="$work/prefix/lib" opam exec -- dune build --profile parity @parity
```

The [checks](../compiled/parity.ml) compare each step with the float64
reference. The host supplies features, step sizes and the coefficients
of the update. The compiled bank keeps the weights and traces. It
checks E0 item 1, the door log and 64 steps each on flip and float/reset.
A separate one-step row for an untaken action keeps its entire state.
A [bank head](../lib/bank.ml) covering all first actions takes every
transition. Its ratio determines how much of the old trace survives.

The trace cell keeps its state and both matrices of sensitivities.
At fixed weights the check differentiates an unroll of 16 steps,
selecting the loss at each step in turn. Two further streams check
64 steps each. One multiplies a gate input by 40. The candidate stays
moderate, so this check makes no claim about its sensitivity when
tanh saturates. On that stream each sensitivity row must agree within
10⁻⁹ times its largest absolute reference entry. A separate check
multiplies the small terms by exp(40) before comparing them to one
in magnitude. This catches a gate or a carry
that has rounded to zero. The usual bound is 10⁻¹² absolute plus
10⁻¹² relative. The hand checks retain their own bounds.

Two details matter on this revision. The CPU's approximate tanh calls
the single-precision `tanhf` even for double inputs. The compiled cell
expresses tanh with a double-precision exponential. In the unroll,
use `recip` for the reciprocal of a vector. Differentiating a scalar
divided by a vector can reuse the first entry's derivative for the
other entries.

These checks cover the bank and trace cell only. The recorded
experiments still use the host reference.

## First compiled path

| Requirement | Starting point in staging | Acceptance test in DeepSchema |
|---|---|---|
| Mutable event inputs and action lookup | [Recurring host feeds](https://github.com/lukstafi/ocannl-staging/blob/7d33157e7a7636bf67bd274af4b34841b890f13e/test/training/bench_host_feed_step.ml), [embedding gradient test](https://github.com/lukstafi/ocannl-staging/blob/7d33157e7a7636bf67bd274af4b34841b890f13e/test/training/embedding_ids.ml), [NN blocks](https://github.com/lukstafi/ocannl-staging/blob/7d33157e7a7636bf67bd274af4b34841b890f13e/lib/nn_blocks.ml) | Feed two action IDs without rebuilding. Compare a logical one-hot times a table to direct array lookup. Repeated IDs accumulate into one row. |
| A bank of linear heads | [Classifier test](https://github.com/lukstafi/ocannl-staging/blob/7d33157e7a7636bf67bd274af4b34841b890f13e/test/training/fused_classifier.ml), [tensor expressions](https://github.com/lukstafi/ocannl-staging/blob/7d33157e7a7636bf67bd274af4b34841b890f13e/docs/syntax_extensions.md) | All heads as one matrix times the features. For one-step questions a mask selects the head whose action was taken. Normalize by valid predictions, never by zero. |
| An update that is not a gradient | [Operations](https://github.com/lukstafi/ocannl-staging/blob/7d33157e7a7636bf67bd274af4b34841b890f13e/tensor/operation.ml), [training API](https://github.com/lukstafi/ocannl-staging/blob/7d33157e7a7636bf67bd274af4b34841b890f13e/lib/train.mli) | GQ(λ) with θ, w and e all computed from old values. Reproduce item 1 of [E0](experiments.md#e0--numbers-to-reproduce-first), then the reference trajectory on the door log. Include a one-step head whose action was not taken, with nonzero θ and w. It must not move. Include a two-step head at λ > 0 whose first action was taken. Its trace and weights must follow the reference through the second transition. |
| Cut gradients at a step boundary | `Operation.stop_gradient` | The item recursion takes no gradient through the previous item values. Changing an upstream parameter changes the carried value but gets no loss gradient through it. |
| Shared weights through time | [Tensor expressions](https://github.com/lukstafi/ocannl-staging/blob/7d33157e7a7636bf67bd274af4b34841b890f13e/docs/syntax_extensions.md), [training example](https://github.com/lukstafi/ocannl-staging/blob/7d33157e7a7636bf67bd274af4b34841b890f13e/test/training/bigram.ml) | For the GRU baseline, allocate parameters once. Unroll 1, 2 and 8 cells with shared leaves. Trainable count stays fixed. Compare a two-step gradient to a reference that sums both uses. |
| Persistent state between steps | [Training API](https://github.com/lukstafi/ocannl-staging/blob/7d33157e7a7636bf67bd274af4b34841b890f13e/lib/train.mli), [SGD implementation](https://github.com/lukstafi/ocannl-staging/blob/7d33157e7a7636bf67bd274af4b34841b890f13e/lib/train.ml) | Traces, sensitivities and item values survive from one launch to the next. A skipped step leaves them intact. |
| Multiple independent futures | [Checkpoint API](https://github.com/lukstafi/ocannl-staging/blob/7d33157e7a7636bf67bd274af4b34841b890f13e/lib/checkpoint.mli), [fresh process example](https://github.com/lukstafi/ocannl-staging/blob/7d33157e7a7636bf67bd274af4b34841b890f13e/test/training/resume_checkpoint.ml) | An uninterrupted CPU trajectory equals the restored trajectory. The restart arms of Q3 fork from one checkpoint. |
| Materialized observations | [Context API](https://github.com/lukstafi/ocannl-staging/blob/7d33157e7a7636bf67bd274af4b34841b890f13e/arrayjit/lib/context.mli) | Read answers and state only at requested boundaries. Scoring against the filter cannot alter the training trajectory. |

### Routine construction

1. Build a fixed graph per shape and unroll length with `%op`. Use dense
   affine operations, tanh and elementwise gates. For a sigmoid at x let
   r = exp(−|x|). Its two tails are r/(1+r) and 1/(1+r). Choose the
   smaller one for the gate when x is negative and for its complement
   otherwise. Subtracting a rounded gate from one loses the small tail.
   For the GRU baseline specify the reset gate
   placement once. Use candidate tanh(Wx + U(reset × h) + b), and new state
   complement × h + update × candidate in both implementations.
2. Start with host-owned detached carry and the action mask. Supply them
   as writable inputs. Materialize the outgoing state before applying
   the parameter update. At a boundary the outgoing state is a numeric
   input to the next graph. Distinct input/output buffers prevent a
   later computation from reading a partially overwritten old state.
3. Build a scoring path with `Train.forward` and a training path with
   `Train.grad_update`, then `Train.sgd_update`. Use
   `Ir.Assignments.sequence` for the ordered update. Inspect
   `Train.trainable_params` separately from the parameter set that must be
   saved. If the whole objective is masked, skip the step unless a
   zero-gradient step was explicitly requested.
4. Initialize with `Train.init_params`. Compile fixed paths once via
   `Train.to_routine` and pass the returned context on. Use
   `Context.from_host` or `Context.set_values` for writable inputs,
   and thread the resulting context through `Context.run`. Log builds,
   launches and transfers. Do not reuse a stale context after a restore.
   First check that a scoring call and training forward on identical
   pre-update data agree. If sharing graph roots is awkward, use a separate
   evaluator with explicit checked parameter transfer.
5. For GQ(λ), the residual-test regressor and the trace-cell
   sensitivities, keep the host implementation as oracle. Then express
   each update in `%cd` with persistent materialized state and
   `Ir.Assignments.persisting` for parameter mutations. The scalar
   `update_gate` on built-in SGD skips an entire step. It does not
   select which head learns. For a one-step question mask the whole
   update of a head whose action was not taken: θ, w and the trace.
   Masking the error alone is not enough, since w still moves by
   −dot(w,x) x when δ is zero. A question that runs for several steps
   has no such mask. Its head processes every transition from the
   start of an episode to termination, and the ratio ρ does the
   selecting: a zero ratio cuts the trace and a later outcome still
   reaches the earlier action through it. Mask such a head only
   outside its episodes. Test read-before-write order for θ, w and e
   against saved old values.
6. Item creation changes how many state features exist. Allocate items
   at their cap and mask the unused ones, so the graph stays fixed when
   an item is created or pruned. A graph that does change needs a
   checked parameter mapping.

### Shapes and ownership

| Buffer | Logical shape | Mutated by |
|---|---|---|
| Action IDs, observations, valid mask, lane reset | batch × time | feeder |
| Head weights θ, auxiliary weights w, traces e | questions × features | GQ update |
| Item values, item mask | batch × item cap | item recursion, creation and pruning |
| Item recursion weights | pairs of action and observation × item cap × 2, or × (item cap + 1) with a full matrix | item update |
| Residual-test weights | hosts × history features | creation test |
| Trace cell W, V and biases | width × input, width | trace update |
| Trace cell state h and sensitivities P_W, P_V | batch × width, batch × shape of W and V | recurrence |
| GRU matrices, biases and state | by the usual formula | optimizer, recurrence |
| RNGs, stream cursor, world state, filter, intervention flags | host record | runner |

At 256 drawers the bank is 512 heads over at most 129 features. The
residual test holds about 1.8 million weights. A trace cell of width
128 reading the previous action and the observation has a 514-wide
input, so W, V and each sensitivity hold 65,792 values, 257 KiB per
lane in FP32. Check measured peaks, including the host.

## Checkpoint semantics are part of the experiment

Maintain a schema with a version and explicit field names. Build
`Checkpoint.training_state ~routines` with every routine carrying state.
Include via `~extra` any device buffers exchanged between routines that no
one routine both reads and writes. Compare the discovered set with an
independent inventory. The host-side `progress.extra` is a different field.
Use it for small serialized host state, the experiment version, seed
identities and manifest digest. Store the host generator in `progress.host_rng`
and serialize any additional streams independently. For larger host stores
write immutable content-addressed data first and record its hash in the
checkpoint. Refuse a missing or mismatched blob.

On restore, rebuild the same graph in the same construction order, initialize,
then call `Checkpoint.restore` and retain its returned context. The checkpoint
identifies nodes by ID. Keep arm-dependent choices in input masks where
possible. A model with a different graph needs a checked parameter mapping,
not a full-state restore. `Tensor.checkpoint` and `Tensor.rewind` concern
graph inference. They do not fork a live trained learner.

First exercise this protocol in fresh processes. Run 32 updates, save, and
resume for another 32. Compare all 64 pre-update answers, item decisions,
state digests and the next sampled action with an uninterrupted run. Require
bit equality on a deterministic CPU configuration. Add one omission test
per field family. A lost trace must change the next GQ update, a lost
cursor must change the next event, and a wrong item mask must change a
known answer. A mutation on one branch must leave the sibling unchanged.

## The first recurrence to compile

Use the [trace cell](../RESEARCH.md#state-constructed-or-trained) as the
first workload for #952. Start with ordinary addition and
multiplication, no final pointwise activation, time as the scan axis and
one independent carry per lane and channel. The elementwise gate and
candidate are ordinary tensor expressions. The following specifies
semantics, not an API that exists today.

```text
A[t] = 1 − g[t]                  B[t] = g[t] u[t]
h[t] = A[t] h[t−1] + B[t]        h[−1] = incoming carry
```

For a reset before a valid event, replace A by zero and retain B. For
padding use A=1 and B=0 and mask that loss. Never reset on padding. At
a truncation boundary pass the last valid state by value and cut
gradients. Materialize the training trajectory and budget it at storage
precision. Begin with FP32.

**Acceptance fixture.** Use a nonzero initial state, two lanes with
different reset positions and distinct channel gates. Compare a float64
host loop, static unroll and the future primitive. Check every output,
final state and gradient. For upstream trajectory gradients G and a
length T, sweep backwards.

```text
H[T−1] = G[T−1]
H[t]   = G[t] + A[t+1] H[t+1]
∂A[t]  = H[t] h[t−1]             ∂B[t] = H[t]
∂init  = A[0] H[0]
```

In a valid unmasked step the gate derivative is H[t] times
(u[t] − h[t−1]). At a reset the previous state in that expression
is zero. Test length one, an exact zero coefficient, a reset inside the
block and a padded tail. A loss only after a reset must send no
gradient to the preceding carry. At frozen weights, two concatenated
forward blocks must agree with one long block. Test the intentional
backward cut separately.

**Limits of the proposed primitive.** All A and B values must be
available before scanning. A GRU gate reading a dense transform of the
previous hidden vector violates this condition, so the GRU baseline
remains unrolled. The graded item recursion is affine in the vector of
item values, with coefficients chosen by the action and the
observation. In the workshop's form, an offset and a coefficient on
the item's own value, it is the channel recurrence above with A and B
looked up by the pair. With a full matrix per pair, as on the two
benchmarks, it fits only if the primitive admits a matrix carry. Do
not assume that it does.

**A second consumer.** The [exact sensitivity](../RESEARCH.md#state-constructed-or-trained)
of the trace cell is the same recurrence with one more axis. For W use
the channel coefficient A[t] = 1 − g[t] broadcast along the input axis,
and B[t] the outer product of g[t] (1 − u[t]²) with x[t]. The carry has
the shape of W for each lane. Read it at every step where a loss
arrives. Resets and padding follow the rules for h. Do not
differentiate through it. The fixture adds one comparison: at frozen
weights, diag(∂L/∂h[t]) P_W[t] equals the gradient of an unroll from
the same initial state for every t in a 16-step stream. Under online
updates the sensitivity is carried across parameter changes by design.
Record that as staleness, not as an error.

For fixed features and a recorded action stream the GQ eligibility trace
also fits, with A = γλρ and B = x. Compare a trace trajectory against
the online reference. The head weights and auxiliary weights still
interact at each step. Keep those updates sequential. Batching them
changes the experiment.

Two consecutive affine steps compose as (A₂ A₁, A₂ B₁ + B₂). This gives
[#1122](https://github.com/ahrefs/ocannl/issues/1122) an associative
example with identity (1,0). Validate the serial lowering first. Any
regrouped implementation needs separate numerical tests. A parallel
schedule or a speedup does not follow from #952 alone.

## Escalation to OCANNL

| Trigger observed in the prototype | Smallest upstream capability worth investigating | Local fallback |
|---|---|---|
| Static unroll is costly for the trace cell | [#952](https://github.com/ahrefs/ocannl/issues/952) with the fixture above. The existing [prefix scan rewrite](https://github.com/lukstafi/ocannl-staging/blob/7d33157e7a7636bf67bd274af4b34841b890f13e/arrayjit/lib/prefix_scan.mli) covers special reductions. | Short static unroll |
| Dense recurrent gates or the item recursion dominate | [General scan design on #60](https://github.com/ahrefs/ocannl/issues/60#issuecomment-6601980926) and [#1759](https://github.com/ahrefs/ocannl/issues/1759) for memory carries | Short static unroll, host carry, smaller width |
| Frequent disk restores dominate the restart arms | Checked in-memory export/import of a declared device state set with independent buffers | Fresh-process resume and verified sidecars. The reference, which forks by copy, carries the study. |
| A custom update silently loses state under scheduling | Minimal recurring update with explicit persistent writes and a failing two-step test | Reference host update and materialization |
| GPU and CPU disagree beyond tolerance | Minimized program, same weights, input and first divergent tensor, backend flags and a scalar oracle | Keep confirmation on the validated backend |

Profile 100 warmup steps and at least 1,000 timed steps, with synchronization
at timing boundaries. Separate compile latency, host input, forward/backward,
the update and checkpoint overhead. Flag a component for work
if it exceeds a quarter of steady-state time on two representative runs,
or if a correctness failure blocks an experiment. This is a prioritization
rule, not a performance claim. A cross-device check starts with FP32,
absolute tolerance 1e-5 and relative tolerance 1e-4 for one-step tensors.
Compare longer trajectories statistically after one-step agreement.

## First files and tests

| Path | Responsibility | First executable check |
|---|---|---|
| `lib/flip.ml`, `lib/float_reset.ml`, `lib/workshop.ml`, `lib/drawer.ml` | Pure typed generators, each with its exact filter or solver | Same seed gives identical tape. Every number in [E0](experiments.md#e0--numbers-to-reproduce-first). |
| `lib/gq.ml`, `lib/bank.ml` | Float64 GQ(λ) heads and scoring against the filter | Items 1 and 2 of E0, terminal and zero-ratio cases, refusal without support |
| `lib/items.ml` | Creation tests, maintenance rules, pruning | The verdict table from exact statistics. An item is created and removed without changing any other head's answer at that step. |
| `lib/cell.ml` | Trace cell with sensitivities, GRU with a backward pass | Central differences with step 1e-5. Sensitivity against an unroll at frozen weights. |
| [compiled/model.ml](../compiled/model.ml), [compiled/step.ml](../compiled/step.ml) | OCANNL graph and compiled execution | Item 1 of E0, two-step gradients, parity with the reference over 64 steps |
| `bin/run.ml`, `bin/analyze.ml` | Manifest-driven execution and analysis | A tiny run emits raw records and an independently recomputable summary. |

Run the pure tests with `dune runtest`. The [CPU parity check](#cpu-parity-check)
uses `dune build --profile parity @parity` with the OCANNL prefix.

Save a result under
`runs/<manifest-digest>/` with the manifest, input hashes, revision and
working-tree status for both projects, device and software versions,
precision, RNG states, compile options, checkpoints, event log and metrics.
Choose a new directory when the treatment changes. Store large artifacts
outside Git and retain a small reproducible fixture in the repository.
