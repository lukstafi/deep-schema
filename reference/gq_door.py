"""E0 items 1 and 2: one GQ(lambda) update, and the door example.

Run: python3 reference/gq_door.py
"""

import math
from fractions import Fraction as F

from _check import check, finish, show

print("E0 item 1: one update")
# A scalar terminal step. All right-hand sides use the old values.
x, theta, w, e_prev = 1.0, 0.2, 0.1, 0.0
c, alpha, alpha_w = 1.0, 0.1, 0.2
gamma_next = 0.0                      # terminal: no continuation
lam, rho, gamma_here = 0.5, 1.0, 1.0  # irrelevant with a zero old trace
x_next = 0.0
e = x + gamma_here * lam * rho * e_prev
delta = c + gamma_next * theta * x_next - theta * x
theta_new = theta + alpha * (
    delta * e - gamma_next * (1 - lam) * (w * e) * x_next)
w_new = w + alpha_w * (delta * e - (w * x) * x)
check("delta", delta, "gq.update.delta")
check("new theta", theta_new, "gq.update.theta")
check("new w", w_new, "gq.update.w")
# A nonterminal trace: e = x + gamma lambda rho e_previous.
check("trace with rho = 2", 1 + 1 * 0.5 * 2 * 2, "gq.trace.ratio_two")
check("trace with rho = 0", 1 + 1 * 0.5 * 0 * 2, "gq.trace.ratio_zero")

print("E0 item 2: the door")
# Junction: detour ends with reward 2, approach gives 0. At the door,
# open gives 6 and give up gives 0. Discount 0.9.
gamma = F(9, 10)
value = gamma * 6                     # "approach, then open"
show("value of approach-then-open", value, 5.4, places=6)
# Behaviour approaches half the time and then opens a quarter of the
# time. Reweighting whole episodes: weight 1/(1/2 * 1/4) on the episodes
# that follow the target, zero on the rest.
p_follow = F(1, 2) * F(1, 4)
weighted = value / p_follow
show("share of episodes with a nonzero weight", p_follow, 0.125, places=6)
show("weighted return on those", weighted, 43.2, places=6)
mean = p_follow * weighted
var = p_follow * weighted**2 - mean**2
show("mean of the estimate", mean, 5.4, places=6)
show("standard deviation", math.sqrt(var), 14.29, places=2)
# A routine whose every step the behaviour follows with probability p
# has whole-episode weight p^-k with probability p^k and zero otherwise.
# Its relative standard deviation is sqrt(p^-k - 1).
show("relative sd at p = 1/2, k = 3", math.sqrt(0.5**-3 - 1), 2.65, places=2)

finish()
