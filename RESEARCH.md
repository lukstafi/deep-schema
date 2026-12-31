# DeepSchema · Where do the questions come from?

Research plan, 25 December 2026 · [Experiments](docs/experiments.md) · [OCANNL](docs/ocannl.md) · [The earlier plan](docs/one-exposure.md)

An agent pulls the left handle of a drawer with a red mark. Over a year
that works half the time. In this workshop it has worked every time. A
learner that records "red, left: opens half the time" has an accurate
prediction and has missed what there was to learn.

Drescher's schema mechanism responds by making something up. It adds a
state element that stands for whatever unseen condition makes the pull
work. Then it asks what else predicts that element, and which actions
bring it about. The original DeepSchema proposal, in 2013, was to rebuild
that mechanism on gradient temporal-difference learning. GQ(λ) and Horde
say how to learn the answer to a question about a way of behaving. They
do not say which questions to pose. This plan tests Drescher's answer.

## Scope and provenance

The [project](https://github.com/lukstafi/deep-schema/tree/d4c3201e72e122b228627065a26ab91af040bf69)
began as a wish to redo [*Made-Up Minds*](https://lukstafi.github.io/notes/drescher-made-up-minds.html)
with the off-policy methods of [Maei and Sutton](https://doi.org/10.2991/agi.2010.22).
[Learning About What You Do Not Do](https://lukstafi.github.io/notes/learning-about-what-you-do-not-do.html)
restates the case and names what is missing. A learner can prepare for
goals it has not met by predicting, off-policy, what many behaviours
would achieve. But every such prediction answers a question someone
posed. "The world supplies the answers, but not the questions."

The plan of 22 to 24 December started from a company announcement about
recall that strengthens after one exposure. An audit found that most of
its first study could be derived on paper. [A note](docs/one-exposure.md)
keeps what that work established. This plan replaces it.

Others have been here. State what they settled before claiming anything.

- [Holmes and Isbell](https://proceedings.neurips.cc/paper/2004/hash/18bb68e2b38e4a8ce7cf4f6b2625768c-Abstract.html)
  (2004) extended the schema mechanism to discrete sensors and to worlds
  with hidden state. They kept counts for one-step schemas under random
  actions, with no goals. They found Drescher's test for inventing a
  state element "simply too restrictive" and replaced it. They let other
  schemas predict the invented element where Drescher used a timer. On
  four small benchmarks their learner came within 0.02 of
  [predictive state representations](https://proceedings.neurips.cc/paper/2001/hash/1e4d36177d71bbb3558e43af9577d70e-Abstract.html)
  in error. On speech frames they switched invented elements off to keep
  the run tractable. They list three limits: effects that take more than
  one step, continuous sensors, and no way to abstract over similar
  schemas.
- [Temporal-difference networks](https://doi.org/10.1145/1102351.1102463)
  learn predictions about predictions.
  [Makino and Takagi](https://www.snowelm.com/~t/research/pub/Makino2008ICML.pdf)
  (2008, §§2–3) expand a leaf by asking what it will predict after
  each action. A second network tries to reconstruct the leaf's
  prediction from the observation and earlier nodes. For expansion,
  its short-term mean squared error must be at least the long-term
  mean. The latter must reach a threshold yet be no larger than the
  parent's. The leaf's own mean squared error against its prediction
  target must also exceed a scaled share of the parent's by a set
  margin. They divide the number of matches of the leaf's action
  sequence by the number of matches of the parent's sequence and
  multiply by a scale factor whose value they do not give (eqs. 12–18).
  Only the five- and eight-state rings showed a need for expansion.
  On float/reset, Paint, Tiger and Network the authors found that
  the sigmoid network could learn as well without it (§4, Fig. 3).
- [Parr and colleagues](https://users.cs.duke.edu/~parr/icml07.pdf)
  (2007, §§3–3.2) add the Bellman error as a state feature. This is
  the expected sum of reward and discounted next value, less the
  current value. They show when an approximate feature tightens a
  bound on value error. The test uses the angle between the feature
  and the Bellman error (Theorem 3.6).
  With noiseless data they suggest checking the fit by a dot product.
  On a 50-state chain and in Puddle World they fit features for each
  action to sampled errors. They stop adding them when the largest
  absolute value of the latest feature falls below 10⁻⁵ (§4.2).
- [Veeriah and colleagues](https://arxiv.org/pdf/1909.04607)
  (2019, §§2–4) fix the number of questions per run. They learn what
  signals to predict under the agent's policy and, on Atari, how to
  discount them. They follow the effect of changing the questions
  through several learning steps to reduce the main task's loss,
  usually summed over those steps (eq. 3). They use Collect-Objects,
  Puddleworld and 57 Atari games.
- [Rafiee and colleagues](https://arxiv.org/pdf/2210.14361)
  (2023, §3, Algorithm 1) periodically replace the lowest-scoring
  tasks past a minimum age. Each task trains its own features.
  Its score sums their contributions to the main task's action
  values. Each contribution is a running average times the sum of
  the feature's absolute weights to the main task's actions (eq. 1).
  The text on p. 4 averages the feature's magnitude. Equation 2
  averages its signed value, so positive and negative values can
  cancel. In Four-Rooms, Maze and Pinball the new tasks aim
  to reach random locations or drive high-scoring features trained
  by the main task to their maximum (§§4–5). Questions chosen
  [at random](https://arxiv.org/abs/2102.04897) are a strong baseline.
- [Successor features](https://arxiv.org/abs/1606.05312) turn a bank of
  predictions into decisions when the goal changes.

The [residual test](#three-tests-for-a-new-item) borrows the idea of
fitting the error from Parr and colleagues. Like Makino and Takagi,
we want to tell missing state from chance as the learner runs. None
of these four studies uses the share of error predicted from extra
history to decide when to invent a state element. We can compare that
rule with the two schema rules on worlds with exact answers. The aims
are a checked implementation, the cost curves named below and a
recurrent workload for OCANNL.

## What a world this small can tell us

The audit of the earlier plan left a rule. Before running an experiment,
try to derive its outcome. An outcome that a page of algebra or a short
script settles is a test of the build. It is not a finding. Almost
everything in a designed world of a few dozen states is of that kind.
The [protocols](docs/experiments.md) list those outcomes with numbers.
Here are the ones that shaped the plan.

- **One-step questions need no off-policy machinery.** A question about
  the next step, learned as an action value at λ=0, uses no importance
  ratio and no bootstrap. Counts suffice. Gradient TD matters only for
  questions about behaviour that runs for several steps.
- **Context can remove most of an apparent need for hidden state.** On
  the float/reset benchmark a predictor that sees nothing is 0.0739
  from the exact answer in mean squared distance. One that reads the
  current observation is 0.0324 away, and one that reads the previous
  action 0.0021. One invented element with the best linear update is
  0.0012 away. Four chained predictions are exact. Holmes and Isbell's
  contexts held sensor values and no actions. Their error of 0.134 is
  what a learner with no history gets.
- **The residual test stops early there.** Once a head reads the
  previous action, history explains under 2% of its remaining error.
  At the reference threshold of 10% no item is made.
- **The three creation tests disagree on known cases.** The table in
  [Three tests for a new item](#three-tests-for-a-new-item) gives each
  verdict. No experiment is needed to know which test fires where.
- **A greedy search cannot find an exclusive-or context.** In the drawer
  the mark alone and the convention alone each leave reliability at one
  half. Neither will be added first.
- **With exact forecasts a bank ranks any policy library correctly.** A
  critic trained for the old goal loses exactly where the best policy
  changes. A model fitted to a two-step game matches the oracle wherever
  the log has support.

A pilot belongs to the same rule. A short script gave the chain of four
predictions to a one-step temporal-difference learner on float/reset.
Its [replication](runs/e1-chain/pilot-summary.txt) puts the final
block at 0.001865 over 30 seeds, close to the pilot's 0.0018.
That is a limit of the comparison at a fixed step. With λ = 1
and a decaying step the [supplied chain](runs/e1-chain/long.txt)
beats 0.0012 on 29 seeds, averaging 0.000938. One run diverges.
[Discovering the chain](runs/e1-chain/float-reset.txt) is harder.
At a share of 0.001 it forms only once in 30 runs. At the reference
share the test stops at one item on every seed.

### What cannot be derived

These four quantities are the study. Each has a rule for what it would
change.

| Quantity | Comparison | What would change the plan |
|---|---|---|
| Q1. Steps to reach the exact filter as the world grows | Constructed items against a recurrent state trained by the same errors, with the item cap equal to the recurrent width, on the workshop at 16, 64 and 256 drawers | [Judge keeping and finding separately](docs/experiments.md#stage-1--frozen-comparison-at-16-and-64-drawers). The factor of two applies to median arrival times where both sources arrive on most seeds. A decision to drop item construction and keep schemas for auxiliary questions waits for 256 drawers. **There [finding holds](docs/experiments.md#does-finding-hold-at-256-drawers), and keeping has not been judged,** because no trained memory ran at that size. So this decision [stays open](#what-the-first-two-workshop-sizes-settle) |
| Q2. Items made per hidden cause, online | Three creation tests, random hosts, and random hosts with pruning by use, with the number of hosts per cause varied | If the count follows the number of hosts under every test, report the size at which construction stops paying. Holmes and Isbell reached that point on speech |
| Q3. Recovery when structure changes | Regroup the drawers partway through. Constructed items kept, constructed items pruned, trained state | If stale items cost more than relearning from nothing, items need garbage collection before anything else. [E2 says](docs/experiments.md#the-rule-for-q3) how to tell. **They do cost more, at 16 and at 64 drawers.** A learner that [drops the items that fail their own test](docs/experiments.md#what-came-out-when-the-world-changed) is not slower than a new one. For the smallest learner, dropping them [decides whether it recovers at all](docs/experiments.md#does-the-smallest-learner-recover-at-64-drawers) |
| Q4. One real stream | Speech frames, against a published table learner and a persistence baseline | If items must be switched off here too, the mechanism stays a small-world result. **The rule did not fire.** Creation could stay on, but the [reference test](docs/experiments.md#can-items-stay-switched-on) made no items. A [stress run](runs/e4/manifest.json) kept 100 without a refusal and made 118 more frozen mistakes than the matched heads without items. A benefit from the reference rule on speech remains unproven. |

Decision quality after a change of goal is a fifth readout. With
one-step questions it follows from prediction quality, so it is reported
and not counted among the open quantities.

### What the first two workshop sizes settle

Give the learner one item for each hidden cause. It still has to
keep the item's prediction up to date. Compare it with two trained
memories. Count a seed as arriving once its error stays below the
target at every remaining check. The [30-seed results](runs/e2/confirmation/table.csv)
give counts and median steps among arrivals on the doubling grid. A dash
means no seed arrived, so there is no median.

| Drawers | Supplied items | Trace cell | GRU | Parallel discovery | Keeping | Finding |
|---|---|---|---|---|---|---|
| 16 | 0/30, — | 30/30, 256,000 | 23/30, 1,024,000 | 0/30, — | Fails | Undecided |
| 64 | 0/30, — | 0/30, — | 0/30, — | 0/30, — | No verdict | Undecided |

At 16 drawers both trained memories reach the target on most seeds
even though supplied items never do. At 64 neither memory does.
Only the heads given exact beliefs reach the target there, on
30/30 seeds with a median of 512,000 steps. Neither size lets us
judge finding because the supplied items miss at both.

On [five fresh development seeds](runs/e2-supplied/table.csv)
at 64 drawers, pooling updates between pulls of a convention
cut its error from 0.20715 to 0.00401. For sticking drawers,
giving the item the exact reset left error at 0.08176, while
giving it the exact recovery between pulls brought it to 0.00338.

On [five further streams](runs/e2-recovery/table.csv), the items
learned which pulls mattered and fitted the rise by least squares.
Sticking head error fell to 0.02162 without the key. The items
themselves still missed much of the rise after long waits.
In a control with the true grouping given from the start, also
giving the fit the exact previous value cut sticking head error
from 0.02073 to 0.01066. Without either hint, overall error was
0.00680 and only one seed finished below the target.

The limit on the fitted line caused the rest of the miss. It kept an
item's value from running away but also cut the size of each step up.
Bounding the value itself instead brought overall error to 0.00262
without the key on [ten further streams](runs/e2-climb/table.csv).
All ten finished below the target of about 0.0064. So at 64 drawers
an item can learn when a sticking drawer reopens from its own
predictions. The recorded verdicts above used the old update. Judging
keeping again at 64 took new confirmation seeds, at the end of this section.

That rule's test for which pulls matter was set by hand at 64 drawers.
At 16 it missed 67 of 80 sticking handles that matter and no seed
reached the target. A [new test](docs/experiments.md#can-one-test-find-the-pulls-that-matter-at-every-size)
looks back in proportion to the number of actions and asks how sure a
change is, not how large. With nothing set per size, all
[ten fresh streams](runs/e2-grouping/table.csv) at 16 drawers and all
ten at 64 reached the target without the key. Overall error was 0.00075
and 0.00254. It missed none of the 1,200 pulls that matter and added two.

So one rule now keeps supplied items accurate at both sizes. In a count
without training it found all 1,920 pulls that matter on five streams
at 256 drawers and added three. Items [learn the slower climb
there](docs/experiments.md#does-the-learner-reach-the-target-at-256-drawers)
too. The window relies on causes that last in proportion to the
number of actions, as this world's do. Dropping items still requires that
last size.

The [growth results](docs/experiments.md#stage-1-results) show
what the test does find. At 64 drawers, reducing the number of
causes from 32 to 18 leaves parallel residual discovery at about
64 items. It makes copies for the handles of a shared convention
and covers only five of 1,920 sticking drawers across layouts and
seeds. With groups of four, counting the time since the last
pull up to 64 steps instead of 16 recovered all 16 sticking drawers
on each of [three development seeds](runs/e2-reach/table.csv).
The test kept 96 items for 24 causes on each seed. Overall error
rose slightly. How the count scales across layouts remains open.

Put the two together and the learner has to do everything itself: notice
that something is missing, make an item for it, learn which pulls matter
and learn to predict. On [ten fresh development streams](runs/e2-found/table.csv)
at 16 drawers it does. Overall error is 0.00060 and every stream reaches
the target of about 0.0063. At 64 drawers it does not. Error is 0.00794
against a target of about 0.0064, and no stream arrives.

The [cause](docs/experiments.md#do-items-the-learner-finds-reach-the-target)
is not in the items. At 64 the learner found all 240 causes, and its
sticking items are off by only 0.00092. Half the sticking drawers were
found after step 1,339,500, though. By then the heads that read the items
learn with less than a tenth of their first step. Starting the heads'
steps again when an item arrives brings all ten streams to the target,
with an error of 0.00121.

That restart is now the rule. On [ten further streams](runs/e2-heads/table.csv)
at each size it brings found items to the target on all ten, with an error
of 0.00058 at 16 drawers and 0.00133 at 64. Items supplied from the start
are not affected. Three [gentler rules](docs/experiments.md#how-should-the-heads-learn-when-an-item-comes-late)
were not clearly better. The best of them restarts only the heads that a
new item concerns. It adds no noise, but at 64 drawers it ends with twice
the error on sticking drawers, because it gives late items less time at a
large step.

So at both sizes a learner can invent the state it needs here and predict
well with it, provided that whatever reads a new item is still able to
learn. The price is noise in every head for as long as items keep coming.
At 256 drawers it [ended](docs/experiments.md#why-do-accurate-items-miss-at-256-drawers)
after 22 to 34 million pulls on three development streams.

The creation test has the same weakness. It fits predictions of its own
before it makes an item, and their steps shrink while a handle waits. A
likely effect is that a new item goes unnoticed for a while, and the test asks
for another one for the same cause. [Starting those steps again](docs/experiments.md#should-a-waiting-candidates-step-start-again)
whenever items arrive cures much of this. On [ten further streams](runs/e2-clock/table.csv)
at 64 drawers it makes 19 copies a stream instead of 32. The last cause gets
its item after 1.61 million pulls instead of 2.10, and error is 0.00118
against 0.00163. At 16 drawers the steps have shrunk much less, and almost
nothing changes.

So one lesson holds twice. Whatever has to notice something new must still be
able to learn when it comes.

All of this was found on development streams. A
[second series](docs/experiments.md#do-the-verdicts-change-on-fresh-streams)
then put the learner to the same rule on 30 fresh streams a size, with
everything fixed before the first of them ran. The learner makes several items
for one cause, so finding is judged twice. One learner may keep N/2 items, as
many as the memories have channels, and the other 2N. The
[counts](runs/e2-fresh/table.csv) are again arrivals and median steps.

| Drawers | Supplied items | Trace cell | GRU | Found, at most N/2 | Found, at most 2N |
|---|---|---|---|---|---|
| 16 | 30/30, 128,000 | 30/30, 256,000 | 25/30, 1,024,000 | 0/30, — | 30/30, 256,000 |
| 64 | 30/30, 2,048,000 | 0/30, — | 0/30, — | 14/30, 4,096,000 | 30/30, 4,096,000 |

| Drawers | Keeping | Finding, at most N/2 | Finding, at most 2N |
|---|---|---|---|
| 16 | Fails | Fails | Holds |
| 64 | Holds | Fails | Holds |

So a learner can invent the state it needs in this world, if it has room to
spare. At 64 drawers it then reaches the target on every stream, with an
error of 0.00119, and neither trained memory does on any.

With N/2 items it fails the rule at both sizes, because on most streams it
misses the target that supplied items reach. That does not say how it compares
with a memory of the same width. At 16 drawers it loses to both memories. At
64 it does better than either, with an error of 0.00693 against 0.01378 for
the trace cell and 0.04102 for the GRU. What it lacks is room. A third to two
thirds of the N/2 slots go to second and third items for causes it already
has, and the sticking drawers that come later find none. Each one left out
costs as much as answering with a constant.

Three of these verdicts rest on a tie. At 16 drawers the trace cell takes
exactly twice the supplied items' time, which is as much as the rule allows
before keeping would hold. Found items with room to spare also take exactly
twice as long, at both sizes. The verdicts of the first series stand beside
these. They were about an earlier learner.

A learner can notice this itself. Each item chooses the pulls that matter to it.
If it then speaks for them, the handles it chose need no item of their own, and
an item that still waits at one of them can go. With [this rule](docs/experiments.md#can-a-learner-manage-with-n2-items)
and at most N/2 items the learner reaches the target on all
[ten further streams](runs/e2-copies/table.csv) at each size. It ends with
exactly one item for each cause, 6 at 16 drawers and 24 at 64. Without the rule
it covers every cause on none of them. It takes twice the supplied items' median
time at 16 drawers and the same time at 64. It removed 177 items in these runs,
and each time another item for the same cause stayed.

So in this world N/2 slots are enough to invent the state. The rule relies on
causes that share no pulls. These ten streams were not a confirmation series,
and the verdicts above stand.

An item can also choose a wrong pull by chance, and then speak for a cause it does
not follow. [Planting such mistakes](docs/experiments.md#can-dropping-spare-copies-lose-a-cause)
lost no cause in [297 trials](runs/e2-wrong/table.csv) at 16 and 64 drawers, within
streams of 65,536 pulls per drawer. When the handle that would have served was silenced, another
handle of the cause got the item. That is no guarantee. The other handle still has to
pass its test, get a place and collect its labels, and at 64 drawers one cause waited
for a million pulls. One sure way to lose a cause is to silence all its handles. For a
sticking drawer two mistakes do that, and without the removal of stale items it
stayed lost in all six trials. In a world where causes share pulls it may need no
mistake at all. A shared pull rightly matters to both causes. If the item of one cause
chooses it, it is silenced for the other for as long as that item keeps it. No run
tests this yet. So before this rule goes to such a world, it needs a way to tell a
pull that is shared from one that belongs to a single cause.

For 256 drawers this left two questions open. The room that N/2 slots leave
for second items grows with the world, and their number grew more slowly from
16 to 64, so the smaller limit may matter less there. But with the larger
limit 19 of 30 runs at 64 drawers arrive only at the last check of the
doubling grid, and at 256 more time per drawer is needed.

A [first look](docs/experiments.md#does-the-learner-reach-the-target-at-256-drawers)
at that size, on three development streams, shows how much. Within the usual
length even exact beliefs miss the target. They [arrive](runs/e2-look/lengths.csv)
at 32,768,000 pulls, about twice that length. Supplied items miss it at four times
the usual length, with an error of 0.01024 against 0.0064. The items themselves
are accurate, with an error of about 0.0005. The heads that read them all at once learn too
slowly.

The [step of the heads](docs/experiments.md#why-do-accurate-items-miss-at-256-drawers) is
the cause. It is divided by the squared length of the input, and most of that length is
the items' means, which say nothing. Take the mean of each input out, and on the same three
streams the supplied items [end at 0.00135](runs/e2-centre/seeds.csv) and reach the target
at about the usual length. At 16 and 64 drawers nothing gets worse. With such heads
the learner's own items reach the target at 256 drawers too, on all three streams, and
N/2 slots suffice. They take about twice the supplied items' time, because the
creation test finds its items one after another. So the time to find them all
grows with both the number of causes and the number of handles.

The two trained memories [do not gain](docs/experiments.md#do-the-trained-cells-gain-from-centred-heads-too)
from such heads. We tried them on the same three streams, at 16 and 64 drawers. At 64 neither
reaches the target with either step. The trace cell gets worse and [ends at](runs/e2-centre/cells.csv)
0.0198 instead of 0.0126, and the GRU stays at about 0.04. The finding that items are worth
keeping at 64 drawers rests on both memories missing the target. On these streams the better
step for the items does not change that. Each memory kept the step of its own that was chosen
for the old heads, and another might suit the new ones better.

A [series on ten fresh streams](docs/experiments.md#does-finding-hold-at-256-drawers) then judged
finding at 256 drawers, at four times the usual length and with such heads for every source.
The rule was fixed before the first stream. **Finding holds at both limits.** The learner covers
all 96 causes and reaches the target on all ten streams. Its
[median time](runs/e2-256/ratios.csv) is 1.61 times that of supplied items with at most N/2 items
and 1.92 times with at most 2N. The rule allows 2, and the second figure is only one step of the
time grid below that. On two of the ten streams it is 2.18. On the coarser grid that decided at
the smaller sizes, both medians stand at exactly 2, which also holds.

| | Exact beliefs | Supplied items | Found, at most N/2 | Found, at most 2N |
|---|---:|---:|---:|---:|
| Streams that arrive | 10 of 10 | 10 of 10 | 10 of 10 | 10 of 10 |
| Median pulls, finer grid | 1,878,024 | 16,384,000 | 26,386,274 | 31,378,744 |
| Median pulls, doubling grid | 2,048,000 | 16,384,000 | 32,768,000 | 32,768,000 |
| [Error](runs/e2-256/table.csv) left on conventions | 0.00004 | 0.00061 | 0.00055 | 0.00051 |
| Error left on sticking drawers | 0.00033 | 0.00382 | 0.00142 | 0.00087 |
| Error left on coins | 0.00021 | 0.00020 | 0.00032 | 0.00045 |
| Error left overall | 0.00015 | 0.00131 | 0.00071 | 0.00058 |
| Median items at the end, copies among them | | 96, 0 | 96, 0 | 142, 46 |
| Last cause gets its first item, median pulls | | At the start | 22.6 million | 29.4 million |

The learner with N/2 slots removes its copies and ends with one item for each cause. What takes
the time is the search for the last causes. We had
[predicted](docs/experiments.md#does-finding-hold-at-256-drawers) that every run arrives and that
finding holds at both limits, with ratios of about 1.65 and 2.0. The second was called close to a
coin toss. The final errors, the copies and the time of the last item also came out about as predicted.

This is not the third point of a curve. The verdicts at 16 and 64 drawers rest on the older
heads, and with N/2 slots on a learner that did not remove copies yet.

The search itself [can be much shorter](docs/experiments.md#can-the-learner-search-for-several-items-at-once).
A new item used to empty the evidence of every handle that still waited for one. Now each handle also
watches its history while it waits, so a new item can be read at once and empties only the handles it
is about. On three development streams at 256 drawers the last cause then has its item
[after 5.8 to 6.9 million pulls](runs/e2-search/seeds.csv) instead of 22.8 to 24.4 million. The learner
reaches the target after 13.8 million instead of 27.6 and makes no copies. This is for N/2 slots with
copies removed. With 2N slots and copies kept, more copies come. The time to find all items still
grows almost with the square of the number of drawers. Which search a new series at 16 and 64
drawers should use is open, and no verdict changes.

**That growth comes from the creation test and not from the world.** The test
[has no constant input](docs/experiments.md#what-does-a-waiting-handle-of-a-sticking-drawer-lack).
A sticking drawer's handle needs one to make use of the time since its last pull. It had to build it
from inputs whose number grows with the drawers. In an experiment that adds a constant, the last
sticking item at 256 drawers comes [after 0.80 to 1.08 million pulls](runs/e2-wait/seeds.csv) instead
of 6.5 to 6.9 million. From 64 to 256 drawers the time then grows 3.7 times and not 14 times. So the search need
not stand in the way of a larger world. This is one step between two sizes on three development
streams.

**But finding the items sooner does not make the learner better.** With the constant it
[reaches the target later](docs/experiments.md#does-the-learner-end-up-better-with-that-constant) at 256
drawers, after 16.4 million pulls instead of 13.8. Its error is then [1.6 to 1.7 times](runs/e2-constant/verdict.json)
as large. At 16 and 64 drawers its errors hardly change. The heads that read the items now take the time. Their learning rate
shrinks with time and starts again only when a new item arrives. When all items come early, it is
small before the heads have learned to read them.

**That shrinking step is the cause, and another one cures it.** In an experiment the heads of the learner with
early items also started their step again whenever the slower learner got an item. The items stayed the same,
and the error fell [from 1.63 to 0.49 times](runs/e2-shrink/verdict.json) that of the slower learner. A learner
cannot copy such times. But it can change
[how its step shrinks](docs/experiments.md#how-should-the-heads-keep-learning-when-the-items-come-early).
The step used to shrink by the same factor after so many labels in every world. Now it shrinks more slowly for
a head that reads many items, and faster for one that reads few. The learner with the constant then reaches the target at 256 drawers after 9.7 million pulls instead of 13.8, and ends no worse
at 16 and 64. So a faster search does pay once the heads can follow. This rests on three development streams,
which also served to choose the one number of the new step. No verdict changes. The learners of the recorded
series, and the handed items they are compared with, still have the old step.

It also settles only half of what the decision to drop item construction waits for. A learner can
find its items in time in the largest world here, so the search is no reason to drop them.
Keeping was judged at 16 and 64 drawers only. There it fails once, on a tie, and holds once. No
trained memory has run at 256, so we do not know whether one would reach the target there
without any items.

**That half stays open, and with it the decision.** Milestone M3
[closed](https://github.com/lukstafi/deep-schema/issues/20) without it because of its cost. The
supplied items need 16.4 million pulls, and a memory is too slow only if it needs more than twice
that. So a stream must be twice as long as the usual 16.8 million pulls to show it. Ten such
streams take about 290 core-hours for the trace cell and 930 for the GRU, worked out from
[one timing of each](https://github.com/lukstafi/deep-schema/issues/20#issuecomment-8104107256).
The trace cell alone would settle it only by arriving in time. Until such a series runs, we
neither drop the items nor claim that this size needs them.

At the two smaller sizes, items have to be dropped once the world changes. We
regrouped the drawers partway through 30 [fresh streams](runs/e2-change/table.csv)
a size. The learner that keeps all its items recovers later than one that starts
from nothing, with a median of 362,039 pulls against 181,019 at 16 drawers and
2,896,309 against 2,435,496 at 64. Without its old items the delay is gone. So
[garbage collection comes first](docs/experiments.md#what-came-out-when-the-world-changed).
Items that no longer fit still explain a little, and that hides the new causes
from the test that makes items.

A simple rule is enough. Each item goes on testing the pulls it chose and goes
when one fails. Nobody tells the learner of the change. At 16 drawers it then
shows no clear difference from a new learner. At 64 it is faster, because the
items that still hold stay. The trace cell and the GRU, trained on at 16 drawers, do not
recover on any stream. With their steps started again they do on 6 and 12 of 30.

The smallest learner that finds its own items also removes its copies, so it ends with one item for
each cause. For it the rule decides whether it recovers at all. On
[30 further streams](docs/experiments.md#does-the-smallest-learner-recover-at-64-drawers) at 64 drawers,
with heads that take out the means, it recovers on every one if stale items go and is faster than a new learner.
If they stay it recovers on none, because the old items speak for every handle of the new groups. The
[figures](runs/e2-lean/table.csv) stand beside what was predicted, in brackets.

| | Kept | Weeded | Fresh start |
|---|---:|---:|---:|
| Arrive before the change | 30 of 30 (30) | 30 of 30 (30) | |
| Recover | 0 of 30 (0 or 1) | 30 of 30 (30) | 30 of 30 (30) |
| Median pulls to recover | | 1,722,156 (1,448,155) | 2,048,000 (1,722,156) |
| Error left overall | 0.05077 (0.055) | 0.00044 (0.0005) | 0.00046 (0.0005) |
| Error on conventions | 0.10088 (0.11) | 0.00048 | 0.00049 |
| Error on sticking drawers, stayed | 0.00062 | 0.00051 | 0.00059 |
| Error on sticking drawers, new | 0.00082 | 0.00060 | 0.00062 |
| Error on coins, stayed | 0.00043 | 0.00026 | 0.00028 |
| Error on coins, new | 0.00077 | 0.00025 | 0.00026 |

Both times came one check of the grid later than predicted. The verdict did not depend on that.

So what a learner built is worth keeping in a changing world, provided that it
goes on checking each piece.

That learner still had the slow search for its items. The fast one picks the pulls of each handle
once and for good, which cannot last through a change. If every handle
[goes on looking](docs/experiments.md#does-the-faster-search-work-in-a-world-that-changes) and uses
its newest choice, the two fit together. On three development streams a size the learner recovers after a median of
[98,701 pulls instead of 152,219](runs/e2-again/table.csv) at 16 drawers and 899,201 instead of 1,386,758
at 64. Without a change it finds its items exactly as fast as before. It is a little later than a new
learner with the same search, since it has to notice first which items are stale. With so fast a search, old items
save less time than they cost. To look again only where an item went is not enough: of 30 coins that
began to stick, 29 then never got an item. No learner has met a change at 256 drawers. It should have
this search when it does.

## The learner

### A schema is a question

Drescher's vocabulary maps onto [general value functions](https://lukstafi.github.io/notes/learning-about-what-you-do-not-do.html#questions-and-answers)
almost term by term.

| Schema mechanism | Here |
|---|---|
| Item | A feature of the present moment, observed or computed |
| Schema: context, action, result | A one-step question. The target policy takes the action, the question stops after one step, and the outcome is the result item. The context is what the head may read |
| Reliability | The head's answer |
| Marginal attribution of results | At this scale, pose the question for every pair of action and item |
| Marginal attribution of context | The choice of features and conjunctions a head reads |
| Synthetic item | A second answer to a question, from a head that reads history. It is exported as a feature and as an outcome for other questions |
| Composite action | An option: a policy with a stopping rule. Its questions run for several steps |

Two rows carry the plan. An invented item needs no semantics of its
own. It is the answer to "would this schema succeed now?" given by a
predictor that can see more than the present observation. And a
composite action is where the 2013 wish applies, because a question
about an option is learned from fragments of behaviour that follow it
only in part.

### The bank

Each question specifies an observed cumulant c, continuation γ, target
policy π and features φ(s,a). A head predicts the sum of future
cumulants after a given first action, following π from then on. Begin
with tabular features, then the state sources below crossed with the
action. Fit separate linear GQ(λ) heads on the same behaviour stream.
Follow the [GQ quick reference, equations 1–6](https://sites.ualberta.ca/~amw8/GQ.pdf)
with unit interest. For each logged transition, compute all right-hand
sides from the old weights θ and auxiliary weights w.

```text
x = φ(s,a)                         x' = sum_b π(b|s') φ(s',b)
ρ = π(a|s) / μ(a|s)                e = x + γ(s) λ ρ e_previous
δ = c + γ(s') dot(θ,x') - dot(θ,x)
θ_next = θ + α [δ e - γ(s') (1-λ) dot(w,e) x']
w_next = w + α_w [δ e - dot(w,x) x]
```

Zero e at the start of an episode and set γ(s') to zero at termination.
A one-step question terminates at once, so δ is the outcome minus the
answer and the trace is x. Log the probability μ gave the action when it
was sampled. A zero ratio cuts the inherited trace and leaves the
observed first action free to train its own value. Refuse a question
about behaviour the log does not support. Monitor ratio tails, feature
norms and both weight norms. Keep the first implementation in plain
OCaml on float64 arrays.

The exact filter of each test world gives the true answer to every
question at every step, whichever action was taken. Score all heads at
all steps against it. No importance weights enter the evaluation.

### Three tests for a new item

A host is a question whose answer stays away from zero and one. Three
tests decide whether to invent an item for it.

- **Local consistency**, Drescher's test. An activation soon after a
  success succeeds far more often than the host does overall.
- **Exhausted context**, the test of Holmes and Isbell. Enough
  activations have passed and no single feature raises reliability by a
  set ratio.
- **Predictable residual.** A second linear predictor reads history
  features ψ that the head cannot see and tries to predict the head's
  error. Create an item when it explains a set share of that error on
  activations it has not yet trained on.

```text
δ[t]   = z[t] − dot(θ, x[t])                 at each activation of the host
r[t]   = dot(u, ψ[t])                        computed before the update below
u      = u + α_u (δ[t] − r[t]) ψ[t]
share  = 1 − sum (δ − r)² / sum δ²           over the last n activations
```

Parr and colleagues use the fitted function itself as the new feature
(§4.2). Here the fit decides whether to create an item. We score each
prediction of the error before learning from that outcome, against
predicting zero error. [How the item keeps state](#keeping-an-items-state)
is a separate choice.

The auxiliary weights w of GQ(λ) are this estimator applied to the
head's own features. At λ=0 they hold the least-squares prediction of δ
from x. The test points the same estimator at features the head lacks.
Start ψ with the host's last outcome and the steps since, the previous
action, and decayed traces of each action and each action paired with
its observation, at rates 0.5 and 0.9.

| Host | Reliability | Soon after a success | History predicts the outcome | Local consistency | Exhausted context | Predictable residual |
|---|---|---|---|---|---|---|
| A drawer under a lasting convention | 0.5 | succeeds again | yes | fires | fires | fires |
| float/reset, "reset, see 1" | 0.73 | succeeds if repeated at once, as it does after a failure | yes, by floats since the last reset | fires | fires | fires |
| flip, "move left, see 1" | 0.5 | fails if repeated at once | yes, by the last move | silent | fires | fires |
| A drawer that sticks after opening | 0.52 | less likely than usual | yes, by time since the last pull | silent | fires | fires |
| A drawer that opens on a coin | 0.5 | unchanged | no | silent | fires | silent |

The verdicts are for a fixed reference setting, so that the table can
be an acceptance test. Heads read the current observation and nothing
else. A host has reliability between 0.1 and 0.9. Local consistency
compares success within a window after a success with overall
reliability, and fires on a margin of 0.2. The window is one step on
the two benchmarks and 2N steps in the workshop. Exhausted context
fires when no value of the current observation raises reliability by a
ratio of 1.2. On float/reset an observation of 1 does, from 0.73 to 1.
For that test alone the host there is the question refined by "the
last observation was 0", with reliability 0.58. The residual test
fires on a share of 0.1.
For the reference verdict replace the linear predictor's r by the
exact filter's answer minus the head's answer, both for the same step.
Then δ − r is the outcome minus the filter's answer, and the share is
the head's D divided by the sum of D and the filter's own squared
error. It is 0.86 for the convention drawer, 0.21 for float/reset, 1
for flip, 0.31 for the sticking drawer and zero for the coin. Tune
thresholds for online use separately and leave these fixed.

Local consistency misses any condition that the action itself uses up.
Exhausted context cannot tell a hidden condition from chance. On these
five cases the residual test agrees with the truth. That is by
construction and proves nothing about it. The open question is what
each test costs online ([Q2](#what-cannot-be-derived)).

### Keeping an item's state

An item is only as good as its current value. Compare four ways to
maintain it.

| Rule | State after an activation of the host | State between activations |
|---|---|---|
| Duration, as in Drescher | The outcome | Held for the mean duration seen so far, then off |
| Predicted, as in Holmes and Isbell | The outcome | Set when a reliable schema with the item as result fires. Binary |
| Graded recursion | For each pair of previous action and new observation, an offset plus a linear function of the previous values of all items, regressed on the observed outcomes of the item's question | The same function |
| Recurrent cell | Whatever the cell learned | Whatever the cell learned |

The graded recursion is the update of a predictive state representation
with the questions chosen by the tests above. Its coefficients belong
to the pair of action and observation. One set of coefficients for
all pairs is not enough. On float/reset a reset sets the item to 1
whatever it held, and a float gives 0.334 + 0.178 y. The first needs a
coefficient of zero on the old value and the second 0.178. On the two
benchmarks keep a full matrix per pair. In the workshop keep, per
pair, an offset and a coefficient on the item's own previous value.
That is enough there: a pull on the item's host sets it from the
observation, and any other action moves it toward its resting value.

A chain needs longer
questions. When a host has an item, pose for each action the question
"take this action, then would the host succeed?". Its outcome is the
host's observed outcome two steps on, available whenever the behaviour
takes that action and then activates the host. Its head reads the
current items. If history predicts that head's residual, the question
receives an item of its own, and the step repeats from there. The
test must use observed outcomes. Where an action's observation is
fixed, as after a float, an item's own next value is a linear function
of what the heads already read. A question about that value leaves no
residual however poor the item is.

On float/reset the graded recursion needs a chain of four for the
exact filter. [E0](docs/experiments.md#e0--numbers-to-reproduce-first)
shows that two hand-set sigmoid predictions can come close. With
zero or small random weights the learner's median error was 0.000634.
Given the hand-set weights its median error was 0.000320 at
800,000 steps and fell to 0.00000163 as the steps shrank.
The frozen pair ended at 0.000000136. After the
first item, history explains about 1% of the error on the longer
question "float, then reset", so the reference threshold stops at
one. Whether a longer chain is ever worth its items
is part of Q2.

### State: constructed or trained

The same heads can read state from several sources. Hold the heads, the
stream and the update count fixed and vary the source.

| Source | What it holds | Learned by |
|---|---|---|
| None | The current observation | nothing |
| Previous action | One step of history | nothing |
| Fixed traces | Decayed sums of past actions and observations at set rates | nothing |
| Items | One graded value per invented item | The recursion above, without gradients through time |
| Trace cell | A gated cell whose gate and candidate read the input alone | Its exact sensitivity, below |
| GRU | An ordinary gated recurrent state | Backpropagation through 8 steps |
| Oracle | The exact filter's belief | nothing |

The trace cell is the [minGRU](https://arxiv.org/abs/2410.01201) form.
Its input x holds the previous action and the new observation. All
products between vectors below are elementwise.

```text
u[t] = tanh(W x[t] + b)             g[t] = sigmoid(V x[t] + c)
h[t] = (1 − g[t]) h[t−1] + g[t] u[t]
```

Its step Jacobian is the diagonal 1 − g[t] and does not depend on the
state. Each parameter then has an exact sensitivity of its own shape,
carried forward by the recurrence that carries h. Row i of P_W holds the
derivative of h_i[t] with respect to row i of W.

```text
P_W[t] = (1 − g[t]) P_W[t−1] + g[t] (1 − u[t]²) x[t]ᵀ
P_V[t] = (1 − g[t]) P_V[t−1] + g[t] (1 − g[t]) (u[t] − h[t−1]) x[t]ᵀ
∂L[t]/∂W = diag(∂L[t]/∂h[t]) P_W[t]
```

At fixed weights this is the exact gradient of a loss read from h[t],
over the whole past, with x taken as given. It needs no unroll, which
suits a learner that updates at every step. With an update at every
step it mixes old and new weights. First match an unroll at frozen
weights, then measure the staleness. This cell can hold flip to any
precision. It cannot hold float/reset exactly. The filter there is a
sum of five geometric sequences in the number of floats since the last
reset. Two have a negative ratio, and the cell's decay 1 − g lies
between zero and one.

The linear analysis of [Maei and Sutton](https://doi.org/10.2991/agi.2010.22)
assumes fixed features. Heads on a trained state read features that
move. Measure how fast a head goes stale when its source keeps
training, and whether a slower source or a faster head repairs it.
Deep networks trained on one long stream also
[lose plasticity](https://doi.org/10.1038/s41586-024-07711-7). The
workshop's change of structure shows a loss of this kind. A trace cell or GRU
that trains on [recovers on none of 30 streams](docs/experiments.md#what-came-out-when-the-world-changed),
where new ones reach the target on 30 and 25. Starting their steps again repairs
only part of it.

### Questions that run for several steps

A schema whose action is itself a routine asks about an
[option](https://doi.org/10.1016/S0004-3702(99)00052-1). "If I inspect
the mark and then pull the handle it indicates, will the drawer open,
and how many inspections will that cost?" The behaviour stream follows
such a routine only in fragments. This is the case GQ(λ) was built for.

The first such questions come from the two-step drawer game, where
every answer can be enumerated. The checks there are of the build: one
update by hand, the trace under a zero ratio, convergence where the log
has support, and refusal where it has none. Longer routines over the
workshop follow only if the one-step study leaves a reason to build
them.

### Deciding with the bank

When a goal is a weighted sum of predicted outcomes, re-ranking a
library of policies from their forecasts is
[successor features with generalized policy improvement](https://arxiv.org/abs/1606.05312).
The bank answers a new weighting with a dot product. Its answer is as
good as its predictions and as wide as the behaviour that produced the
log. Where the behaviour never did what a question asks, nothing was
learned, and a feature shared with other actions can supply a confident
guess. The [protocols](docs/experiments.md#e3--the-drawer-game) report
regret by state source and by how concentrated the behaviour was, and
flag each unsupported answer.

## Build order and decisions

Write code before revising this plan again. The next change to these
documents should cite a number from a run.

| Milestone | Deliverable and exit test | If it fails |
|---|---|---|
| M0 · Worlds and oracles | Pure OCaml generators for flip, float/reset, the workshop and the drawer game, each with its exact filter or solver. `dune runtest` reproduces every number quoted in [E0](docs/experiments.md#e0--numbers-to-reproduce-first). | Fix the world or the number before fitting anything. |
| M1 · A bank on given questions | Tabular and linear GQ(λ) heads on float64 arrays. One-step and two-step questions against exact answers. Refusal without support. The no-history and previous-action rows of E1. | Reduce to one update and compare every field with the hand computation. |
| M2 · Items | Three creation tests and four maintenance rules on flip and float/reset. The verdict table above, reproduced. Then the chain on float/reset, against the pilot. | Report which rule fails on which benchmark. Holmes and Isbell's tables give the comparison. |
| M3 · Growth | The workshop at three sizes. Q1, Q2 and Q3 with the trained sources beside the constructed one. | Report the largest size at which each source reaches the filter, and stop there. |
| M4 · A real stream and decisions | Speech frames for Q4. Goal change and coverage in the drawer game and the workshop. | Report the binding limit: items, features or support. |
| M5 · OCANNL | The bank and the trace cell compiled, matching the float64 reference. Proceeds in parallel from M1 and gates nothing. | Keep results on the reference and file the smallest failing program. |

M0 to M2 form a complete first study on the two benchmarks, with
published numbers beside every result. M3 is where the plan can fail in
an informative way.

**Set aside.** The surprise clock is dropped. The audit found it cannot
tell noise from news in either form tried. The byte stream is replaced
by Q4. Two questions from the notes fit a small model that reads a
store through attention, and wait for one: how fast
[stored keys go stale](https://lukstafi.github.io/notes/how-llms-could-place-explicit-memories.html#staleness-returns)
under weight updates, and why a model with both a cache and a recurrent
state [sends content to one and settings to the other](https://lukstafi.github.io/notes/every-layer-a-store.html).
Whether [a loop is computation or a training scaffold](https://lukstafi.github.io/notes/the-given-and-the-found.html)
is a separate project.

## Reading alongside the experiments

- [Learning About What You Do Not Do](https://lukstafi.github.io/notes/learning-about-what-you-do-not-do.html)
  is the argument this plan tests. [How Can a Reward Train a Neural Network?](https://lukstafi.github.io/notes/how-can-a-reward-train-a-neural-network.html#learning-values-from-experience)
  has the background on traces and off-policy learning.
- [Notes on *Made-Up Minds*](https://lukstafi.github.io/notes/drescher-made-up-minds.html)
  from 2013 describe the mechanism and what it left unimplemented.
- [Horde](http://incompleteideas.net/papers/horde-aamas-11.pdf) is the
  architecture of many off-policy predictors on one stream.
  [Learning predictive state representations](https://www.cs.utexas.edu/~dpardoe/papers/ICML03.pdf)
  defines flip and float/reset.
- [The Given and the Found](https://lukstafi.github.io/notes/the-given-and-the-found.html)
  separates learning an answer from finding the question.
  [Where Experience Goes](https://lukstafi.github.io/notes/where-experience-goes.html#a-ladder-of-stores)
  places a prediction bank among the other stores a learner has.
