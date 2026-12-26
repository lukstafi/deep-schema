"""E0 items 4 and 7 and E1 settling distances for float/reset.

Five states in a row, 0 to 4, with the reset state at 4. Action f moves
one state left or right with equal chance and stays put when it would
leave the row. Action r jumps to the reset state. The observation is 1
when r is taken in the reset state. Actions are uniform over the two.

Sums over the number of floats since the last reset are cut at K terms.
The weights halve at each term, so what is left out is below 2^-K.

Run: python3 reference/float_reset.py
"""

import math
from fractions import Fraction as F

from _check import check, check_with_pin, finish, require, show

K = 300


def float_step(dist):
    new = [F(0)] * 5
    for s, p in enumerate(dist):
        new[max(s - 1, 0)] += p / 2
        new[min(s + 1, 4)] += p / 2
    return new


# p[k]: the answer to "reset, see 1" after k floats since the last reset.
p = []
dist = [F(0)] * 4 + [F(1)]
for _ in range(K):
    p.append(dist[4])
    dist = float_step(dist)
# P[k]: the share of steps with exactly k floats since the last reset.
# Each step is a reset with probability 1/2, so P[k] = 2^-(k+1).
P = [F(1, 2 ** (k + 1)) for k in range(K)]


def mean(f):
    return sum(P[k] * f(k) for k in range(K))


print("E0 item 4: float/reset")
for k in range(7):
    check(f"p[{k}]", p[k], f"float_reset.p.{k}")
require("p[k+4] = (1 - p[k])/16 + (3/4) p[k+2] for every k computed",
        all(p[k + 4] == (1 - p[k]) / 16 + F(3, 4) * p[k + 2]
            for k in range(K - 4)))

occupied = mean(lambda k: p[k])
check("share of steps in the reset state", occupied, "float_reset.occupied")
check("the same, as a decimal", occupied, "float_reset.occupied.decimal")

# Share of wrong most-likely predictions, over all steps. Half the
# steps are floats, whose observation is always 0 and never wrong.
# With no history the predictor says 1 for every reset.
wrong_none = F(1, 2) * mean(lambda k: 1 - p[k])
check("wrong share, no history", wrong_none, "float_reset.wrong.no_history")
check("the same, as a decimal", wrong_none,
      "float_reset.wrong.no_history.decimal")
wrong_filter = F(1, 2) * mean(lambda k: min(p[k], 1 - p[k]))
check("wrong share, exact filter", wrong_filter, "float_reset.wrong.filter")
check("the same, as a decimal", wrong_filter,
      "float_reset.wrong.filter.decimal")
# Reading the previous action: 1 after a reset, else the majority
# outcome over all k >= 1.
after_float = sum(P[k] * p[k] for k in range(1, K)) / sum(P[1:])
wrong_prev = F(1, 2) * sum(
    P[k] * ((1 - p[k]) if after_float > F(1, 2) else p[k])
    for k in range(1, K))
check_with_pin("wrong share, previous action", wrong_prev,
               "float_reset.wrong.previous_action")
require("p[1] and p[2] sit exactly at one half",
        p[1] == F(1, 2) and p[2] == F(1, 2))

# D on the reset question: the squared distance between a head's answer
# and p[k], averaged over all steps, whichever action is then taken.
d_constant = mean(lambda k: (occupied - p[k]) ** 2)
check_with_pin("D, constant answer", d_constant, "float_reset.d.constant")
# The current observation is 1 exactly when the previous action was a
# reset taken in the reset state. That happens on a share occupied/2 of
# steps, and the exact answer is then p[0] = 1. A previous reset from
# elsewhere also leaves k = 0 but shows observation 0.
saw_one = occupied / 2
answer_after_zero = ((F(1, 2) * (1 - occupied) * 1
                      + sum(P[k] * p[k] for k in range(1, K)))
                     / (1 - saw_one))
check_with_pin("answer after an observation of 0", answer_after_zero,
               "float_reset.answer.after_zero")
d_observation = (F(1, 2) * (1 - occupied) * (1 - answer_after_zero) ** 2
                 + sum(P[k] * (p[k] - answer_after_zero) ** 2
                       for k in range(1, K)))
check_with_pin("D, head reading the current observation", d_observation,
               "float_reset.d.observation")
require("that head still predicts 1 everywhere",
        answer_after_zero > F(1, 2))
d_previous = sum(P[k] * (p[k] - after_float) ** 2 for k in range(1, K))
check_with_pin("D, head reading the previous action", d_previous,
               "float_reset.d.previous_action")

print("E1: float/reset one-step mean D")
# A float always shows 0, so only the reset contributes to the mean.
check_with_pin("float_reset.one_step.observation.mean", d_observation / 2,
               "float_reset.one_step.observation.mean")
check_with_pin("float_reset.one_step.previous_action.mean", d_previous / 2,
               "float_reset.one_step.previous_action.mean")


def one_item(b):
    """Best offset a and distance for an item set to 1 after a reset
    and updated as y <- a + b y after a float. With b fixed, y[k] is
    b^k + a s[k], s[k] = (1 - b^k)/(1 - b), so a is a least-squares fit."""
    Pf = [float(x) for x in P[:120]]
    pf = [float(x) for x in p[:120]]
    s = [(1 - b**k) / (1 - b) for k in range(120)]
    a = (sum(Pf[k] * s[k] * (pf[k] - b**k) for k in range(120))
         / sum(Pf[k] * s[k] ** 2 for k in range(120)))
    d = sum(Pf[k] * (b**k + a * s[k] - pf[k]) ** 2 for k in range(120))
    return d, a


lo, hi = 0.0, 0.9                            # golden-section search over b
g = (math.sqrt(5) - 1) / 2
for _ in range(80):
    m1, m2 = hi - g * (hi - lo), lo + g * (hi - lo)
    if one_item(m1)[0] < one_item(m2)[0]:
        hi = m2
    else:
        lo = m1
best_b = (lo + hi) / 2
best_d, best_a = one_item(best_b)
check_with_pin("one linear item: offset a", best_a, "float_reset.item.offset")
check_with_pin("one linear item: coefficient b", best_b,
               "float_reset.item.coefficient")
check_with_pin("one linear item: D", best_d, "float_reset.item.d")


def least_squares(rows, weights, targets):
    """Weighted least squares by the normal equations. Returns the
    weighted squared residual and the coefficients."""
    n = len(rows[0])
    M = [[sum(w * r[i] * r[j] for r, w in zip(rows, weights))
          for j in range(n)]
         + [sum(w * r[i] * t for r, w, t in zip(rows, weights, targets))]
         for i in range(n)]
    for c in range(n):
        piv = max(range(c, n), key=lambda i: abs(M[i][c]))
        M[c], M[piv] = M[piv], M[c]
        for i in range(n):
            if i != c:
                f = M[i][c] / M[c][c]
                M[i] = [x - f * y for x, y in zip(M[i], M[c])]
    coef = [M[i][n] / M[i][i] for i in range(n)]
    residual = sum(w * (sum(c * x for c, x in zip(coef, r)) - t) ** 2
                   for r, w, t in zip(rows, weights, targets))
    return residual, coef


# Rows for a head at every step: (k = 0, observation 1), (k = 0,
# observation 0), then k = 1, 2, .. with observation 0.
KF = 120
step_weights = ([float(occupied / 2), float((1 - occupied) / 2)]
                + [float(P[k]) for k in range(1, KF)])
step_k = [0, 0] + list(range(1, KF))
step_obs = [1.0, 0.0] + [0.0] * (KF - 1)


# At rest the one-step update regresses on the previous value, holding
# it fixed. This differs from minimizing D through the whole recurrence.
a, b = best_a, best_b
for _ in range(30):
    y = [1.]
    for _ in range(1, KF):
        y.append(a + b * y[-1])
    resting, (a, b) = least_squares([[1., v] for v in y[:-1]], step_weights[2:],
                                    [float(v) for v in p[1:KF]])
for name, value in (("offset", a), ("slope", b), ("d", resting)):
    check_with_pin("resting " + name, value, "float_reset.rest." + name)

# Ideal preceding items give exact probabilities, unlike the fitted
# single item used in the E0 verdict below.
for length in (2, 3, 4):
    targets = [float(p[k + length - 1]) for k in step_k]
    rows = [[1., o] + list(map(float, p[k:k + length - 1]))
            for k, o in zip(step_k, step_obs)]
    d, _ = least_squares(rows, step_weights, targets)
    noise = sum(w * v * (1 - v) for w, v in zip(step_weights, targets))
    check_with_pin(f"ideal share at length {length}", d / (d + noise),
                   f"float_reset.ideal_share.{length}")


def free_item(b):
    """The same item with its value after a reset learned too. Any
    such item, read by a linear head, answers A + B b^k."""
    rows = [[1.0, b**k] for k in step_k]
    return least_squares(rows, step_weights, [float(p[k]) for k in step_k])[0]


lo, hi = 0.01, 0.9
for _ in range(80):
    m1, m2 = hi - g * (hi - lo), lo + g * (hi - lo)
    if free_item(m1) < free_item(m2):
        hi = m2
    else:
        lo = m1
free_d = free_item((lo + hi) / 2)
check_with_pin("one linear item, value after a reset learned too: D", free_d,
               "float_reset.item.free.d")
require("learning that value lowers D by less than 0.000001",
        0 <= best_d - free_d < 1e-6)


def rank(rows):
    rows = [list(r) for r in rows]
    r = 0
    for c in range(len(rows[0])):
        pivot = next((i for i in range(r, len(rows)) if rows[i][c] != 0), None)
        if pivot is None:
            continue
        rows[r], rows[pivot] = rows[pivot], rows[r]
        for i in range(len(rows)):
            if i != r and rows[i][c] != 0:
                f = rows[i][c] / rows[r][c]
                rows[i] = [x - f * y for x, y in zip(rows[i], rows[r])]
        r += 1
    return r


# A chain of n predictions is exact when p[k+n] is a fixed affine
# function of p[k] .. p[k+n-1]. That holds when the rows
# (1, p[k], .., p[k+n]) span fewer than n + 2 dimensions.
def chain_exact(n):
    rows = [[F(1)] + p[k:k + n + 1] for k in range(40)]
    return rank(rows) < n + 2


require("three chained predictions are not exact", not chain_exact(3))
require("four chained predictions are exact", chain_exact(4))


def sigmoid(x):
    return 1 / (1 + math.exp(-x))


# Either reset observation starts the same pair. The float prediction
# has target zero but carries information for the next reset prediction.
r, f = sigmoid(10), sigmoid(-8.885)
two_node_error = 0.0
for k in range(K):
    if k == 1:
        show("F after one float", f, 0.00018, places=5)
    if k == 2:
        show("F after two floats", f, 0.00069, places=5)
    two_node_error += P[k] * ((r - p[k])**2 + f**2) / 2
    r, f = (sigmoid(0.221 - 0.082*r - 1000*f),
            sigmoid(-5.94 - 2.69*r + 26.56*f))
# Each squared error is at most one, so charge the whole tail.
require("two sigmoid predictions give mean D below 1e-6",
        two_node_error + 2**-K < 1e-6)

print("E0 item 7: the verdict statistics for \"reset, see 1\"")
check("reliability", occupied, "float_reset.reliability")
# Local consistency, window of one step: a reset leaves the reset
# state whether or not it succeeded, so an immediate repeat succeeds.
after_success = p[0]
check("success if repeated at once after a success", after_success,
      "float_reset.repeat_after_success")
require("the same holds after a failure", p[0] == 1)
require("local consistency fires (margin 0.2)",
        after_success - occupied >= F(1, 5))
# Exhausted context: an observation of 1 raises reliability to 1.
ratio = 1 / occupied
check_with_pin("ratio by which an observation of 1 raises reliability", ratio,
               "float_reset.ratio.observation")
require("so the host is refined by \"the last observation was 0\"",
        ratio >= F(6, 5))
check("reliability of the refined host", answer_after_zero,
      "float_reset.refined.reliability")
require("exhausted context fires on the refined host",
        F(1, 10) <= answer_after_zero <= F(9, 10))
# Predictable residual: share = D / (D + the filter's own squared
# error on the outcome), over all steps.
filter_error = mean(lambda k: p[k] * (1 - p[k]))
share_observation = d_observation / (d_observation + filter_error)
check_with_pin("share that history explains, head reading the observation",
               share_observation, "float_reset.share.observation")
require("predictable residual fires (share 0.1)",
        share_observation >= F(1, 10))
share_previous = d_previous / (d_previous + filter_error)
check_with_pin("share, head reading the previous action", share_previous,
               "float_reset.share.previous_action")
require("the residual test is then silent", share_previous < F(1, 10))

# After the first item, the next item would belong to the longer
# question "float, then reset, see 1", whose exact answer at a step
# with k floats behind it is p[k+1]. Its head reads a bias, the current
# observation and the first item. The outcome's own variance under the
# filter is p[k+1] (1 - p[k+1]).
item = [1.0]
for k in range(1, KF):
    item.append(best_a + best_b * item[-1])
rows = [[1.0, o, item[k]] for k, o in zip(step_k, step_obs)]
longer = [float(p[k + 1]) for k in step_k]
d_longer, _ = least_squares(rows, step_weights, longer)
err_longer = sum(w * t * (1 - t) for w, t in zip(step_weights, longer))
share_longer = d_longer / (d_longer + err_longer)
check("share for the longer question after the first item", share_longer,
      "float_reset.share.longer_question")
require("the reference threshold stops the chain at one item",
        share_longer < 0.1)

print("The trace cell and float/reset")
# p[k] is a sum of five geometric sequences. The ratios are the
# eigenvalues of the float step, cos(j pi / 5). Solve for the weights
# from p[0..4] and check them on later terms.
ratios = [math.cos(j * math.pi / 5) for j in range(5)]
A = [[r**k for r in ratios] + [float(p[k])] for k in range(5)]
for c in range(5):
    piv = max(range(c, 5), key=lambda i: abs(A[i][c]))
    A[c], A[piv] = A[piv], A[c]
    for i in range(5):
        if i != c:
            f = A[i][c] / A[c][c]
            A[i] = [x - f * y for x, y in zip(A[i], A[c])]
weights = [A[i][5] / A[i][i] for i in range(5)]
require("five geometric sequences reproduce p[5..40]",
        all(abs(sum(w * r**k for w, r in zip(weights, ratios)) - float(p[k]))
            < 1e-9 for k in range(5, 41)))
require("two of the five ratios are negative, with nonzero weight",
        sum(1 for w, r in zip(weights, ratios)
            if r < 0 and abs(w) > 1e-6) == 2)

print("E1: float/reset two-step settling distances")
# The final reset shows 1 with probability p[k+1]. At the middle
# step of the question the observation is always 0 and the previous
# action is always float. The head's answer for each starting cell
# blends that middle step's reset prediction with the cell mean of
# p[k+1]. Score the result against each history's exact p[k+1].
after_next_float = p[1:] + [dist[4]]
float_histories = list(zip(P[1:], after_next_float[1:]))
after_reset = after_next_float[0]
for context, cells, bootstrap, reset_d in (
    ("observation",
     [[(saw_one, after_reset)],
      [(P[0] - saw_one, after_reset)] + float_histories],
     answer_after_zero, d_observation),
    ("previous_action", [[(P[0], after_reset)], float_histories],
     after_float, d_previous),
):
    # Both reset cells have the same exact answer after a float, so
    # the previous-action calculation can combine them.
    for suffix, lam in (("0", F(0)), ("0.5", F(1, 2)), ("1", F(1))):
        d = F(0)
        for cell in cells:
            mean_outcome = sum(w * target for w, target in cell) / sum(w for w, _ in cell)
            answer = lam * mean_outcome + (1 - lam) * bootstrap
            d += sum(w * (answer - target) ** 2 for w, target in cell)
        prefix = f"float_reset.settling.{context}"
        check_with_pin(f"{context}, float, λ = {suffix}", d, f"{prefix}.float.{suffix}")
        if lam == 0:
            # First action reset ends the question at once, as in E0.
            check_with_pin(f"{context}, mean D, λ = 0", (d + reset_d) / 2,
                           f"{prefix}.mean.0")

finish()
