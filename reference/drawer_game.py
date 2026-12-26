"""E0 item 6 and the oracle values of E3: the two-step drawer game.

A hidden convention b and a visible mark m are fair coins. The correct
handle is m XOR b. A calibration trial at the start of an episode tells
the actor b. The first decision is inspect or skip. Inspecting keeps
the mark visible at the second decision and costs one inspection. The
second decision is the left (0) or right (1) handle.

Every value below is an exact expectation over b, m, a policy's own
coin and, for the last part, the noise.

Run: python3 reference/drawer_game.py
"""

from fractions import Fraction as F
from itertools import product

from _check import check, check_with_pin, finish, require

HALF = F(1, 2)


def always(handle):
    """Skip, then pull a fixed handle."""
    return lambda b, m: ("skip", {handle: F(1)})


def informed(b, m):
    """Inspect, then pull the handle the calibration and mark select."""
    return ("inspect", {m ^ b: F(1)})


def informed_after_skip(b, m):
    """The same continuation when the first action was skip: the mark
    is hidden at the second decision, so it flips a fair coin."""
    return ("skip", {0: HALF, 1: HALF})


def remember(b, m):
    """Skip, yet pull the correct handle from the mark seen at the
    first decision. It needs memory the other policies do not have."""
    return ("skip", {m ^ b: F(1)})


def evaluate(policy, q=(F(0), F(0)), red=HALF):
    """Expected success, inspections and noises of a policy. A pull of
    handle x makes a noise with probability q[x]. The mark is red (0)
    with probability `red`, one half in the game as specified."""
    success = inspections = noise = F(0)
    for b, m in product((0, 1), repeat=2):
        first, handles = policy(b, m)
        for handle, prob in handles.items():
            weight = HALF * (red if m == 0 else 1 - red) * prob
            success += weight * (handle == (m ^ b))
            inspections += weight * (first == "inspect")
            noise += weight * q[handle]
    return success, inspections, noise


def utility(policy, cost, w=F(0), q=(F(0), F(0))):
    success, inspections, noise = evaluate(policy, q)
    return success - cost * inspections - w * noise


print("E0 item 6: the drawer game")
s, i, _ = evaluate(informed)
check("inspect and choose correctly: success", s, "drawer.inspect.success")
check("inspect and choose correctly: inspections", i, "drawer.inspect.count")
for policy, name in ((informed_after_skip, "skip, then a fair coin"),
                     (always(0), "always-left"), (always(1), "always-right")):
    s, i, _ = evaluate(policy)
    check_with_pin(f"{name}: success", s, "drawer.skip.success")
    check(f"{name}: inspections", i, "drawer.skip.count")
s, i, _ = evaluate(remember)
check("remember the mark: success", s, "drawer.remember.success")
check("remember the mark: inspections", i, "drawer.remember.count")
gain = evaluate(informed)[0] - evaluate(always(0))[0]
extra = evaluate(informed)[1] - evaluate(always(0))[1]
check_with_pin("cost at the tie", gain / extra, "drawer.tie")
require("inspecting and skipping tie at a cost of 0.5",
        utility(informed, HALF) == utility(always(0), HALF))

print("E3: a change of goal")
library = {"inspect": informed, "always-left": always(0),
           "always-right": always(1)}


def best(lib, cost):
    values = {name: utility(pol, cost) for name, pol in lib.items()}
    top = max(values.values())
    return top, sorted(n for n, v in values.items() if v == top)


for cost, level in ((F(1, 5), "low"), (F(4, 5), "high")):
    check_with_pin(f"inspecting at cost {cost}", utility(informed, cost),
                   f"drawer.inspect.{level}")
    check_with_pin(f"skipping at cost {cost}", utility(always(0), cost),
                   "drawer.skip.success")
low, high = best(library, F(1, 5)), best(library, F(4, 5))
require("strict reversal: inspect is best at 0.2, a fixed handle at 0.8",
        low[1] == ["inspect"] and "inspect" not in high[1])
with_memory = dict(library, remember=remember)
low, high = best(with_memory, F(1, 5)), best(with_memory, F(4, 5))
require("no reversal once remember-the-mark is in the library",
        low[1] == high[1] == ["remember"] and low[0] == high[0] == 1)
# The choice is made after the calibration and before the mark. A
# selector that also saw the mark could pick the fixed handle that is
# correct, and would score 1 at both costs with no inspection.
after_mark = sum(F(1, 4) * max(int(h == (m ^ b)) for h in (0, 1))
                 for b, m in product((0, 1), repeat=2))
require("selecting after the mark would remove the reversal",
        after_mark == 1)

# Why the mark must be fair: with a mark that is red nine times in
# ten, the handle that is correct for red succeeds nine times in ten.
fixed_for_red = lambda b, m: ("skip", {0 ^ b: F(1)})
biased = evaluate(fixed_for_red, red=F(9, 10))[0]
check_with_pin("a fixed handle under a mark red nine times in ten", biased,
               "drawer.biased")
require("it then beats inspecting at any cost above 0.1",
        biased == 1 - F(1, 10))

print("E3: outside what was predicted")
# Each pull makes a noise with probability q_L or q_R. After the
# change the goal charges w per noise.
for q_left, q_right, w, cost in ((F(3, 10), F(3, 5), F(1, 2), F(1, 5)),
                                 (F(1, 8), F(7, 9), F(2, 3), F(4, 5))):
    q = (q_left, q_right)
    require(f"always-left is worth 0.5 - w q_L at q = {q_left}, {q_right}",
            utility(always(0), cost, w, q) == HALF - w * q_left)
    require(f"always-right is worth 0.5 - w q_R at q = {q_left}, {q_right}",
            utility(always(1), cost, w, q) == HALF - w * q_right)
    require("inspecting is worth 1 - cost - w (q_L + q_R)/2 there",
            utility(informed, cost, w, q)
            == 1 - cost - w * (q_left + q_right) / 2)

for quiet in (0, 1):
    q = (F(1, 10), F(9, 10))[::1 - 2 * quiet]
    for name, policy in (("quiet", always(quiet)), ("inspect", informed),
                         ("loud", always(1 - quiet))):
        check_with_pin(f"charge one per noise, {name}", utility(policy, F(1, 5), 1, q),
                       "drawer.noise." + name)

finish()
