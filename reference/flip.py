"""E0 items 3 and 7 and E1 settling distances for flip.

Two hidden states, left (0) and right (1). Action l moves left, r moves
right, u stays. The observation is 1 when the state changed. Actions are
uniform over the three.

Run: python3 reference/flip.py
"""

from fractions import Fraction as F
from itertools import product

from _check import check, check_with_pin, finish, require

ACTIONS = "lru"


def step(state, action):
    new = state if action == "u" else (0 if action == "l" else 1)
    return new, int(new != state)


def window_statistics(k):
    """Joint weights of (the k previous actions, hidden state).

    The state before the window is uniform, which is the stationary
    distribution by symmetry.
    """
    weights = {}
    for start in (0, 1):
        for window in product(ACTIONS, repeat=k):
            state = start
            for a in window:
                state, _ = step(state, a)
            key = (window, state)
            weights[key] = weights.get(key, 0) + F(1, 2) * F(1, 3) ** k
    return weights


def wrong_share(k):
    """Share of wrong most-likely predictions of the next observation,
    for a predictor that reads the k previous actions and the action
    about to be taken."""
    weights = window_statistics(k)
    total = F(0)
    for window in product(ACTIONS, repeat=k):
        for a in ACTIONS:
            count = [F(0), F(0)]
            for state in (0, 1):
                _, o = step(state, a)
                count[o] += weights.get((window, state), 0) * F(1, 3)
            total += min(count)
    return total


def distance_left_question(k):
    """D for "move left, see 1", scored at every step. The exact answer
    is 1 when the state is right and 0 otherwise. The predictor answers
    with the probability of right given the k previous actions."""
    weights = window_statistics(k)
    total = F(0)
    for window in product(ACTIONS, repeat=k):
        left = weights.get((window, 0), 0)
        right = weights.get((window, 1), 0)
        p = right / (left + right)
        total += left * p**2 + right * (1 - p) ** 2
    return total


print("E0 item 3: flip")
check("wrong share, no history", wrong_share(0), "flip.wrong.no_history")
for k in (1, 2, 3):
    check(f"wrong share, {k} previous action(s)", wrong_share(k),
          f"flip.wrong.previous_actions.{k}")
    require(f"which is (1/3)^{k + 1}", wrong_share(k) == F(1, 3) ** (k + 1))
check("D of the left question, no history", distance_left_question(0),
      "flip.d_left.no_history")
for k in (1, 2, 3):
    check(f"D of the left question, {k} previous action(s)",
          distance_left_question(k), f"flip.d_left.previous_actions.{k}")
    require(f"which is 1/4 x (1/3)^{k}",
            distance_left_question(k) == F(1, 4) * F(1, 3) ** k)

print("E0 item 7: the verdict statistics for \"move left, see 1\"")
# The outcome of the question is 1 exactly when the state is right.
# Enumerate one previous step from the stationary distribution: the
# start state, the action, then the state and observation it leaves.
joint = {}                                   # (observation, state) -> weight
for start in (0, 1):
    for a in ACTIONS:
        state, o = step(start, a)
        joint[(o, state)] = joint.get((o, state), 0) + F(1, 6)
reliability = sum(w for (o, state), w in joint.items() if state == 1)
check("reliability", reliability, "flip.reliability")
# Local consistency, window of one step: after a success, repeat at once.
success = [(st, w) for st in (0, 1)
           for w in [window_statistics(0)[((), st)]] if step(st, "l")[1] == 1]
after_success = (sum(w * step(step(st, "l")[0], "l")[1] for st, w in success)
                 / sum(w for _, w in success))
check("success if repeated at once after a success", after_success,
      "flip.repeat_after_success")
require("local consistency silent (margin 0.2)",
        after_success - reliability < F(1, 5))
# Exhausted context: reliability given each value of the current
# observation, which is the observation the previous step produced.
answer = {}
for o in (0, 1):
    answer[o] = joint[(o, 1)] / (joint[(o, 0)] + joint[(o, 1)])
    check(f"reliability when the current observation is {o}", answer[o],
          f"flip.reliability.observation.{o}")
require("exhausted context fires (no ratio reaches 1.2)",
        F(1, 10) <= reliability <= F(9, 10)
        and max(answer.values()) / reliability < F(6, 5))
# Predictable residual. The head reads the current observation and
# answers with the reliability given it. Its D is the squared distance
# to the exact answer, which is the state itself.
head_d = sum(w * (answer[o] - state) ** 2 for (o, state), w in joint.items())
check("D of a head that reads the current observation", head_d,
      "flip.d.observation")
# The filter knows the state after the first move, and the outcome is
# a function of the state, so its squared error on the outcome is zero.
filter_error = F(0)
share = head_d / (head_d + filter_error)     # share = D / (D + filter error)
check("share of the error that history explains", share,
      "flip.share.observation")
require("predictable residual fires (share 0.1)", share >= F(1, 10))

print("E1: flip one-step mean D")
# Left and right have the same D by symmetry. Stay always shows 0.
check("flip.one_step.observation.mean", F(2, 3) * head_d,
      "flip.one_step.observation.mean")
# The last action either fixes the state, or was stay and showed 0.
check("flip.one_step.previous_action.mean",
      F(2, 3) * distance_left_question(1), "flip.one_step.previous_action.mean")


def two_step_distance(first_action, lam, *, previous_action):
    """Squared distance for a two-step question that continues to left."""
    def cell(action, obs):
        return (action, obs) if previous_action else obs

    # The six stationary (state, previous action) histories are equally
    # likely. Keep repeated states to retain their weights within a cell.
    cells = {}
    for start, action in product((0, 1), ACTIONS):
        state, obs = step(start, action)
        cells.setdefault(cell(action, obs), []).append(state)
    one_step = {
        seen: F(sum(step(state, "l")[1] for state in states), len(states))
        for seen, states in cells.items()
    }
    squared_error = F(0)
    for states in cells.values():
        returns = []
        outcomes = []
        for state in states:
            middle, obs = step(state, first_action)
            outcome = step(middle, "l")[1]
            bootstrap = one_step[cell(first_action, obs)]
            returns.append(lam * outcome + (1 - lam) * bootstrap)
            outcomes.append(outcome)
        answer = sum(returns) / len(returns)
        squared_error += sum((answer - outcome) ** 2 for outcome in outcomes)
    return squared_error / sum(len(states) for states in cells.values())


print("E1: flip two-step settling distances")
# After right the final outcome is 1, and the observation-only head
# bootstraps from 1/2, giving squared bias ((1 - lambda) / 2)^2.
# After stay the middle prediction is 1/2 in either context. Reading
# the previous action at the start resolves the state on 2/3 of steps.
# Those steps contribute squared bias, and the rest contribute 1/4.
for suffix, lam in (("0", F(0)), ("0.5", F(1, 2)), ("1", F(1))):
    for context, previous_action in (("observation", False), ("previous_action", True)):
        right = two_step_distance("r", lam, previous_action=previous_action)
        stay = two_step_distance("u", lam, previous_action=previous_action)
        prefix = f"flip.settling.{context}"
        check(f"{context}, right, λ = {suffix}", right, f"{prefix}.right.{suffix}")
        check(f"{context}, stay, λ = {suffix}", stay, f"{prefix}.stay.{suffix}")
        if previous_action and lam == 0:
            # First action left ends the question at once, as in E0.
            mean_d = (distance_left_question(1) + right + stay) / 3
            check_with_pin("previous action, mean D, λ = 0", mean_d,
                           "flip.settling.previous_action.mean.0")

finish()
