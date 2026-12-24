# One exposure and a delay · what the earlier plan established

[Research plan](../RESEARCH.md) · [Experiment protocols](experiments.md)

The plan of 22 to 24 December 2026 asked a different question from the
current one. This note keeps its results. The full text is in the
repository history: [plan](https://github.com/lukstafi/deep-schema/blob/698cc282a1783f5db6d048be83b1e8e1540fc9d5/RESEARCH.md),
[protocols](https://github.com/lukstafi/deep-schema/blob/698cc282a1783f5db6d048be83b1e8e1540fc9d5/docs/experiments.md).
Nothing here was run on a trained model. Every number is arithmetic on
a rule.

## The question

[Constructor's CLA-1](https://constructoragi.com/cla-1) reports that
recall of a fact told once grows stronger while the model reads
unrelated text, when tested with recurrent and episodic memory cleared.
The page is an announcement. It gives no scoring rule and no update
rule. [What the Lookup Leaves Behind](https://lukstafi.github.io/notes/what-the-lookup-leaves-behind.html)
asked how a learner built to discount isolated errors could do that,
and proposed a fork experiment on a small recurrent model with a
64-slot store. The plan specified it.

## What an audit derived

Each arm of the first study had an outcome that followed from its
definition.

- **Exact keys, no focal cue.** The store is never asked for the focal
  key during the delay. Blocking that slot changes nothing. The effect
  of reading is exactly zero.
- **A learned read with a detached bonus.** A spontaneous hit happens
  on an event about another key. The assisted loss then pushes the
  focal colour down seven times in eight. The effect of reading is zero
  or negative.
- **Teaching at full weight.** With a detached additive bonus the
  taught gradient equals the bare one for every target. The weights
  follow the bare trajectory.
- **A private embedding row.** Under plain gradient descent no
  distractor touches it. The row cannot change during the delay, and
  any gain has to come through shared weights.
- **Readout gain.** The delay keeps training the format of a
  definition. A sharper readout widens a fixed preference with no
  change to the association.

No arm let a read strengthen the episode it returned. The one path
that does is replay from the store: encode the stored cue again and
train on the stored value. That is the consolidation of
[complementary learning systems](https://doi.org/10.1037/0033-295X.102.3.419),
and a gain from it would surprise no one.

## A gate that delays

CLA-1 states that a weight moves only as far as the long-run average of
its updates stands out from its own noise. One rule with that property,
ours and not theirs, scales each step by a consistency score.

```text
m = β m + (1-β) g                  v = β v + (1-β) g²
M = m / (1-β^n)                    V = v / (1-β^n)
a = M² / (V + ε)
θ = θ - η a M
```

Take β=0.95 and ε=1e-8, with n counting updates since the last reset.
Feed one coordinate a single gradient g and then zeros.

| Starting point | First step | Total movement | Share that arrives with the event |
|---|---|---|---|
| Just after a reset | η g | 1.51 η g | 66% |
| Long after, no history on this coordinate | 0.0025 η g | 0.0256 η g | 9.75% |
| Plain gradient descent | η g | η g | 100% |

A coordinate with no history is what a fresh key gets. Under this rule
it learns one exposure at about a fortieth of the plain step, and nine
tenths of that arrives afterwards, on any input, zero gradients
included. That is the shape of the reported effect with no
consolidation behind it. The figures hold while the coordinate gradient
stays well above 4.5e-4. Below that ε shrinks the step further.

This is a hypothesis about any learner that gates updates on signal to
noise. It is not a finding about CLA-1. It makes a prediction that a
party with access could check: the delayed gain should survive a delay
made of zero-gradient steps, and vanish when the optimizer's moments
are reset just after the exposure.

## What is still worth keeping

- **A good memory can make a poor learner.** Let the bare model give
  the right answer probability 0.2 and let a lookup raise it to 0.99.
  The gradient on the bare logit is 0.8 without the lookup and 0.01
  with it. Distilling the assisted answer back restores the other 0.79.
  The identity above says it restores exactly the bare gradient and no
  more.
- **A teacher helps only where no label does.** Rehearsal on a cue
  with no answer supplied is the case in which a stored episode adds
  information.
- **Size the effect before measuring its change.** One clipped step at
  rate 0.01 lowers the loss on its own example by about 0.01 nats
  against a chance level of 2.08.

## What would reopen it

The essay's question concerns a model that reads its memory through
attention and learns in context. A 58,000-parameter recurrent cell with
a logit bonus is a different object, which is why teaching collapsed
into an identity. The question becomes testable on a small model that
has both an attention cache and a recurrent state, with replay from the
store as the consolidation path. That is not scheduled. The current
plan's [set-aside list](../RESEARCH.md#build-order-and-decisions) names
the two neighbouring questions that would share such a model.
