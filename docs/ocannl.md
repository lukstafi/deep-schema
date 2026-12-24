# What DeepSchema needs from OCANNL

[Research plan](../RESEARCH.md) · [Experiment protocols](experiments.md)

The development checkout is **`~/ocannl-staging`**. Its `origin` is
[lukstafi/ocannl-staging](https://github.com/lukstafi/ocannl-staging).
The interface survey below is pinned to
[7d33157e7a7636bf67bd274af4b34841b890f13e](https://github.com/lukstafi/ocannl-staging/tree/7d33157e7a7636bf67bd274af4b34841b890f13e)
on 22 December 2026. Record the actual revision used in each run.
An interface and a neighbouring test are evidence to build on. We have not
yet compiled a DeepSchema model on any backend.

**No OCANNL compiler change is a prerequisite for the pilot that we can
identify today.** The first question is whether a small, stateful user
program can resume exactly, cut gradients at the intended boundaries, and
run long enough at acceptable cost. Make those tests before opening work
in the compiler.

Two goals meet here and should not gate each other. The first study
(M0–M2) runs on the float64 reference in plain OCaml. Its model has
57,792 parameters and a fork is an array copy. Its results do not wait
on a checkpoint format. Exercising OCANNL as its first stateful consumer
is the second goal. It proceeds in parallel as a parity track against
that reference. OCANNL carries the experiments from M3, with the
width-256 hierarchy.

The highest-priority pending OCANNL feature for the hierarchy is
[#952](https://github.com/ahrefs/ocannl/issues/952), the proposed user-facing
semiring recurrence. It is open in the undated v1.4 milestone as of this
survey. M3 can supply a small consumer and a gradient oracle before the
feature lands. M0–M2 can proceed independently.

## Boundary between the projects

DeepSchema owns the streams, worlds, causal ordering, recurrent cell,
episode selection, losses, clocks, traces, numerical reference, interventions
and scoring. OCANNL owns differentiable tensor expressions, compilation,
persistent numeric buffers, backend execution and device checkpointing.
Start with a pure OCaml reference and one CPU backend. The reference is
a complete learner for the pilot, not only an oracle. Add Metal once replay
and gradients pass. Add other backends only to answer a portability or
performance question.

Build DeepSchema as a separate Dune project. Pin the packages from the same
staging revision in a project switch. Check the local pins and build logs
before claiming a backend result. The public library is `neural_nets_lib`
(module `Ocannl`), with `neural_nets_lib.ppx_ocannl` for the syntax
extensions. Link `arrayjit.ir` and `arrayjit.context` when using their modules
directly. Keep backend registration and PPX dependencies explicit. Check
[lib/dune](https://github.com/lukstafi/ocannl-staging/blob/7d33157e7a7636bf67bd274af4b34841b890f13e/lib/dune), [tensor/dune](https://github.com/lukstafi/ocannl-staging/blob/7d33157e7a7636bf67bd274af4b34841b890f13e/tensor/dune) and
[test/training/dune](https://github.com/lukstafi/ocannl-staging/blob/7d33157e7a7636bf67bd274af4b34841b890f13e/test/training/dune) for the distinction between
internal and installed names. Do not copy OCANNL's in-tree test framework
into the application.

## First compiled path

| Requirement | Starting point in staging | Acceptance test in DeepSchema |
|---|---|---|
| Mutable event inputs and token lookup | [Recurring host feeds](https://github.com/lukstafi/ocannl-staging/blob/7d33157e7a7636bf67bd274af4b34841b890f13e/test/training/bench_host_feed_step.ml), [embedding gradient test](https://github.com/lukstafi/ocannl-staging/blob/7d33157e7a7636bf67bd274af4b34841b890f13e/test/training/embedding_ids.ml), [NN blocks](https://github.com/lukstafi/ocannl-staging/blob/7d33157e7a7636bf67bd274af4b34841b890f13e/lib/nn_blocks.ml) | Feed two IDs without rebuilding. Compare a logical one-hot times a table to direct array lookup. Repeated IDs accumulate into one row. |
| Stable loss with soft targets | [Classifier test](https://github.com/lukstafi/ocannl-staging/blob/7d33157e7a7636bf67bd274af4b34841b890f13e/test/training/fused_classifier.ml), `Nn_blocks.softmax` and `cross_entropy_loss` | E0 scalar and multiclass gradients, extreme logits, masked padding. Normalize by valid predictions, never by zero. |
| Teacher isolation and truncated differentiation | [Operations](https://github.com/lukstafi/ocannl-staging/blob/7d33157e7a7636bf67bd274af4b34841b890f13e/tensor/operation.ml), [training API](https://github.com/lukstafi/ocannl-staging/blob/7d33157e7a7636bf67bd274af4b34841b890f13e/lib/train.mli) | `Operation.stop_gradient` on teacher probabilities. Detach the boundary carry. Changing a teacher-only parameter changes the target but gets no loss gradient through it. |
| Shared weights through time | [Tensor expressions](https://github.com/lukstafi/ocannl-staging/blob/7d33157e7a7636bf67bd274af4b34841b890f13e/docs/syntax_extensions.md), [training example](https://github.com/lukstafi/ocannl-staging/blob/7d33157e7a7636bf67bd274af4b34841b890f13e/test/training/bigram.ml) | Allocate parameters once. Unroll 1, 2 and 8 cells with shared leaves. Trainable count stays fixed. Compare a two-step gradient to a reference that sums both uses. |
| Persistent parameters and optimizer state | [Training API](https://github.com/lukstafi/ocannl-staging/blob/7d33157e7a7636bf67bd274af4b34841b890f13e/lib/train.mli), [SGD implementation](https://github.com/lukstafi/ocannl-staging/blob/7d33157e7a7636bf67bd274af4b34841b890f13e/lib/train.ml) | Repeat one routine over a known pulse and zero gradients. Compare all weights and velocities. A skipped step leaves both intact. |
| Multiple independent futures | [Checkpoint API](https://github.com/lukstafi/ocannl-staging/blob/7d33157e7a7636bf67bd274af4b34841b890f13e/lib/checkpoint.mli), [fresh process example](https://github.com/lukstafi/ocannl-staging/blob/7d33157e7a7636bf67bd274af4b34841b890f13e/test/training/resume_checkpoint.ml) | An uninterrupted CPU trajectory equals the restored trajectory. A diagnostic load of weights alone differs on a momentum-sensitive continuation. |
| Materialized observations | [Context API](https://github.com/lukstafi/ocannl-staging/blob/7d33157e7a7636bf67bd274af4b34841b890f13e/arrayjit/lib/context.mli) | Read logits, selected state and counters only at requested boundaries. Repeating a probe cannot alter the training trajectory. |

### Routine construction

1. Build a fixed graph per shape and unroll length with `%op`. Use dense
   affine operations, tanh and elementwise gates. A sigmoid can be expressed
   as 0.5 × (1 + tanh(x/2)). Specify the reset gate placement once. Use
   candidate tanh(Wx + U(reset × h) + b), and new state
   (1 − update) × h + update × candidate in both implementations.
2. Start with host-owned detached carry, episodic offsets and the lookup
   mask. Supply them as writable inputs. Materialize the outgoing hidden
   state before applying the parameter update. At a boundary the outgoing
   state is a numeric input to the next graph. Distinct input/output buffers
   prevent a later layer from reading a partially overwritten old state.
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
5. For additional optimizers, keep a host implementation as oracle.
   Then express the update in `%cd` with persistent materialized state and
   `Ir.Assignments.persisting` for parameter mutations. The scalar
   `update_gate` on built-in SGD skips an entire step. It does not implement
   a coordinate-wise consistency estimate. Test read-before-write order
   for m, v, n and θ against saved old values.
6. Move the ring to device only after profiling. Exact-key reads need
   no learned gather. A small dense similarity matrix plus host top-k
   suffices for a first learned reader. Blocked reads return a valid mask
   and zero offset even when every slot is absent. A row of all minus
   infinity followed by softmax is invalid. For unrolled blocks, begin
   with externally known exact keys. A host reader driven by learned hidden
   states requires a per-step round trip or a second causal pass. Keep
   unroll one for that reader until a measured alternative passes parity.

### Shapes and ownership

| Buffer | Logical shape | Mutated by | Probe from weights alone |
|---|---|---|---|
| IDs, targets, valid mask, lane reset | batch × time | feeder | new prompt |
| Embedding, GRU matrices and biases, readout | see [size formula](../RESEARCH.md#start-with-the-small-end) | optimizer | retain |
| Old and new hidden states | layers × batch × width | recurrence | initialize to zero |
| Last bare forecast and clock accumulators | batch × vocabulary, layers × batch | predictor | fresh start |
| Keys, values, raw cues, IDs, ages, occupancy and utility | batch × slots × fields | episodic store | empty |
| Slow-cell sensitivities P_W, P_V and their biases | batch × layer parameter shape | trace recurrence | no access |
| Moments, update counter, clip statistics | per parameter or scalar | optimizer | no access |
| Question weights, auxiliary weights and traces | questions × action-feature width | GQ update | retain prediction weights only when testing those heads |
| RNGs, stream cursor, environment, intervention flags | host record | runner | separate probe instance |

A slot with a width-256 float32 key and an int32 target costs at least
1,028 bytes. A 256-slot bank costs 257 KiB per lane before IDs, metadata
and staging copies. The 1,444,352-parameter core with FP32 weights,
gradients and two moments costs about 22 MiB before activations, scratch
buffers, a second parameter copy or compiler allocations. Check measured
peaks, including the host. Running forks sequentially from one checkpoint
bounds live model memory.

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
resume for another 32. Compare all 64 pre-update scores, slot decisions,
state digests and the next sampled event with an uninterrupted run. Require
bit equality on a deterministic CPU configuration. Add one omission test
per field family. A lost optimizer moment must change the pulse trajectory,
a lost cursor must change the next event, and a wrong slot mask must change
a known hit. A mutation on one branch must leave the sibling unchanged.

## The first recurrence to compile

Use the [affine slow layer](../RESEARCH.md#can-the-slow-layers-listen-to-the-fast-one)
as the first workload for #952. Start with ordinary addition and
multiplication, no final pointwise activation, time as the scan axis and
one independent carry per lane and channel. The current elementwise gate
and candidate are ordinary tensor expressions. The following specifies
semantics, not an API that exists today.

```text
A[t] = 1 − d[t]                  B[t] = d[t] u[t]
h[t] = A[t] h[t−1] + B[t]        h[−1] = incoming carry
```

For a reset before a valid event, replace A by zero and retain B. For
padding use A=1 and B=0, mask that loss, and advance no clocks. Never
reset on padding. At a truncation boundary pass the last valid state by
value and cut gradients. Preserve the previous fast forecast for the
first surprise of the next block. A new episode uses the fixed start
clock. Materialize the training trajectory and budget it at storage
precision. Begin with FP32.

**Acceptance fixture.** Use a nonzero initial state, two lanes with
different reset positions, a broadcast scalar clock per lane and time,
and distinct channel gates. Compare a float64 host loop, static unroll
and the future primitive. Check every output, final state and gradient.
For upstream trajectory gradients G and a length T, sweep backwards.

```text
H[T−1] = G[T−1]
H[t]   = G[t] + A[t+1] H[t+1]
∂A[t]  = H[t] h[t−1]             ∂B[t] = H[t]
∂init  = A[0] H[0]
```

In a valid unmasked step the gate derivative is H[t] times
(u[t] − h[t−1]). At a reset the previous state in that expression
is zero. Check the reduction of broadcast gradients with a differentiable
test clock, then restore the detached production clock. Test length one,
an exact zero coefficient, a reset inside the block and a padded tail.
A loss only after a reset must send no gradient to the preceding carry.
At frozen weights, two concatenated forward blocks must agree with one
long block. Test the intentional backward cut separately.

**Limits of the proposed primitive.** All A and B values must be
available before scanning their layer. A GRU gate reading a dense transform
of the previous hidden vector violates this condition. So does a clock
computed from the previous all-layer forecast, even when detached.
Detaching cuts a gradient, not a forward dependency. The fast GRU remains
unrolled. Measure the time it takes separately.

**A second consumer.** The [exact trace](../RESEARCH.md#credit-beyond-the-block)
of the affine cell is the same recurrence with one more axis. For W use
the channel coefficient A[t] = 1 − d[t] broadcast along the input axis,
and B[t] the outer product of d[t] (1 − u[t]²) with x[t]. The carry has
the shape of W for each lane, 256 KiB at width 256 in FP32. Read it at
every step where a loss arrives. Resets and padding follow the rules
for h. Do not differentiate through it. The fixture adds
one comparison: at frozen weights, diag(∂L/∂h[t]) P_W[t] equals the
gradient of an unroll with the same cuts for every t in a 16-step
stream. Stop the gradient where each layer's state enters the layer
above, or the two will differ. Under online
updates the trace is carried across parameter changes by design. Record
that as staleness, not as an error.

For frozen features and a recorded action stream the GQ eligibility trace
also fits, with A = γλρ and B = x. Compare a trace trajectory against
the online reference. The head weights and auxiliary weights still
interact at each step. Likewise, an EMA over supplied gradients fits, but
the next online gradient depends on the preceding weight update. Keep
those updates sequential. Batching them changes the experiment.

Two consecutive affine steps compose as (A₂ A₁, A₂ B₁ + B₂). This gives
[#1122](https://github.com/ahrefs/ocannl/issues/1122) an associative
example with identity (1,0). Validate the serial lowering first. Any
regrouped implementation needs separate numerical tests. A parallel
schedule or a speedup does not follow from #952 alone.

## Escalation to OCANNL

| Trigger observed in the prototype | Smallest upstream capability worth investigating | Local fallback |
|---|---|---|
| Static unroll is costly for the affine slow layer | [#952](https://github.com/ahrefs/ocannl/issues/952) with the fixture above. The existing [prefix scan rewrite](https://github.com/lukstafi/ocannl-staging/blob/7d33157e7a7636bf67bd274af4b34841b890f13e/arrayjit/lib/prefix_scan.mli) covers special reductions. | Short static unroll |
| Dense recurrent gates or feedback dominate | [General scan design on #60](https://github.com/ahrefs/ocannl/issues/60#issuecomment-6601980926) and [#1759](https://github.com/ahrefs/ocannl/issues/1759) for memory carries | Short static unroll, host carry, smaller width |
| Per-symbol transfers dominate the learned reader | [#1757](https://github.com/ahrefs/ocannl/issues/1757) covers small top-k separately. Test masks, ties and empty slots, then indexed reads and one-slot writes. | Dense scoring, host ranking, one-hot selection and masked replacement |
| Frequent disk restores dominate paired trials | Checked in-memory export/import of a declared device state set with independent buffers | Fresh-process resume and verified sidecars. The reference learner, which forks by copy, covers M0–M2. |
| Custom optimizer silently loses state under scheduling | Minimal recurring update with explicit persistent writes and a failing two-step test | Reference host update and materialization |
| GPU and CPU disagree beyond tolerance | Minimized program, same weights, input and first divergent tensor, backend flags and a scalar oracle | Keep confirmation on the validated backend |

Profile 100 warmup steps and at least 1,000 timed steps, with synchronization
at timing boundaries. Separate compile latency, host input, forward/backward,
optimizer, retrieval and checkpoint overhead. Compare an empty reader, dense
reader and host loop at fixed weights and tape. Flag a component for work
if it exceeds a quarter of steady-state time on two representative runs,
or if a correctness failure blocks an experiment. This is a prioritization
rule, not a performance claim. A cross-device check starts with FP32,
absolute tolerance 1e-5 and relative tolerance 1e-4 for one-step tensors.
Use non-tied scores for selection parity and an explicit tie test. Compare
longer trajectories statistically after one-step agreement.

## Proposed first files and tests

| Path to create | Responsibility | First executable check |
|---|---|---|
| `lib/stream.ml`, `lib/drawer.ml` | Pure typed generators and exact simulator | Same seed gives identical tape. Enumerate both actions at both stages. |
| `lib/reference.ml`, `lib/gq.ml` | Float64 learner with backward pass, the three optimizers, slow-cell traces and linear predictions | Central differences with step 1e-5, the E0 pulse tables, trace against an unroll with the same cuts, frozen teacher targets, terminal and zero-ratio cases |
| `lib/store.ml`, `lib/replay.ml`, `lib/fork.ml` | Episodes, masks, replay schedules, committed snapshots | Refuse an invalid hit or missing host blob. Delay forks commute with probe order. A replay leaves the stream's state and generators unchanged. |
| `lib/model.ml`, `lib/step.ml` | OCANNL graph and compiled execution | E0, two-step gradients and a frozen-parameter checksum |
| `bin/run.ml`, `bin/analyze.ml` | Manifest-driven execution, per-update attribution and paired analysis | A tiny run emits raw records and an independently recomputable summary. Attribution sums to the measured change within a stated residual. |

Keep pure tests independent of accelerator availability. The intended entry
point is `dune runtest` once these files exist. Save a result under
`runs/<manifest-digest>/` with the manifest, input hashes, revision and
working-tree status for both projects, device and software versions,
precision, RNG states, compile options, checkpoints, event log and metrics.
Choose a new directory when the treatment changes. Store large artifacts
outside Git and retain a small reproducible fixture in the repository.
