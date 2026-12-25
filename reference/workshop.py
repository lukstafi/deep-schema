"""E0 items 5 and 7 for the workshop, and the parameter counts of E2.

N drawers, 2N actions (a drawer and a handle), one observed bit. Half
the drawers follow a convention in groups of G = 4, a quarter stick and
a quarter are coins. Behaviour is uniform over the actions.

The figures come twice: from closed forms, for any size, and from a
step-by-step simulation of the world with its exact filter at 16
drawers, which shares no formula with the closed forms except the
filter's own. The simulation is a seeded run compared within a
tolerance, so it is asked for and not run by default.

Run: python3 reference/workshop.py
     python3 reference/workshop.py --simulate
     python3 reference/workshop.py --simulate --steps 3000000
"""

import argparse
import random

from _check import finish, require, show


def geometric_mean_of_power(q, x):
    """E[x^g] for a gap g >= 1 with P(g) = q (1 - q)^(g - 1)."""
    return q * x / (1 - (1 - q) * x)


def closed_forms(N, G=4):
    """Reliability, the filter's squared error on the outcome, and D of
    a constant answer, for each kind of drawer.

    A group of G drawers is pulled on a share q = G/N of steps, so the
    steps since its last pull are geometric. The same holds for one
    sticking drawer with q = 1/N. Because a geometric gap has no
    memory, the gap seen at a pull and the gap seen at a random step
    have the same distribution, and the figures hold for both.
    """
    h = 0.04 * G / N                 # 0.16/N at G = 4
    r = 1 - 2 * h
    # Convention: the filter gives s = (1 + r^g)/2 to the handle the
    # last seen bit selects. The outcome is that handle with
    # probability s, so the squared error is s (1 - s) = (1 - r^2g)/4.
    conv_err = (1 - geometric_mean_of_power(G / N, r * r)) / 4
    conv_rel = 0.5
    # Sticking: armed with probability p = 1 - (1 - u)^g, u = 1/N.
    u = 1 / N
    e1 = geometric_mean_of_power(u, 1 - u)
    e2 = geometric_mean_of_power(u, (1 - u) ** 2)
    stick_rel = 1 - e1
    stick_err = e1 - e2              # E[p (1 - p)]
    out = {}
    for kind, rel, err in (("convention", conv_rel, conv_err),
                           ("sticking", stick_rel, stick_err),
                           ("coin", 0.5, 0.25)):
        const_err = rel * (1 - rel)  # squared error of the constant answer
        d_const = const_err - err    # its D: distance to the filter's answer
        out[kind] = dict(rel=rel, err=err, const_err=const_err,
                         d_const=d_const, share=d_const / (d_const + err))
    weights = {"convention": 0.5, "sticking": 0.25, "coin": 0.25}
    out["overall"] = {key: sum(weights[k] * out[k][key] for k in weights)
                      for key in ("err", "const_err", "d_const")}
    return out


def simulate(N, steps, seed):
    """The world as E2 states it, one step at a time, with the filter."""
    rng = random.Random(seed)
    groups = N // 8
    h, u, window = 0.16 / N, 1 / N, 2 * N
    kinds = []
    for g in range(groups):
        kinds += [("convention", g, mark) for mark in (0, 1, 0, 1)]
    kinds += [("sticking", None, 0)] * (N // 4)
    kinds += [("coin", None, 0)] * (N // 4)
    bit = [rng.random() < 0.5 for _ in range(groups)]
    seen = [None] * groups           # bit revealed at the group's last pull
    age = [None] * groups            # steps since then
    armed = [True] * N
    gap = [None] * N                 # steps since a sticking drawer's pull
    last = {}                        # (drawer, handle) -> (step, outcome)
    # by_obs[o]: count, successes, sum and sum of squares of the
    # filter's answer, over activations whose current observation is o.
    stats = {k: dict(n=0, opened=0, err=0.0, after=[0, 0, 0, 0],
                     by_obs=[[0, 0, 0.0, 0.0], [0, 0, 0.0, 0.0]])
             for k in ("convention", "sticking", "coin")}
    previous_obs = 0
    for t in range(steps):
        drawer, handle = rng.randrange(N), rng.randrange(2)
        kind, g, mark = kinds[drawer]
        if kind == "convention":
            if age[g] is None:
                p = 0.5
            else:
                same = 0.5 * (1 + (1 - 2 * h) ** age[g])
                p_bit = same if seen[g] else 1 - same      # P(bit = 1)
                p = p_bit if (handle ^ mark) == 1 else 1 - p_bit
            o = int(handle == (mark ^ int(bit[g])))
            seen[g], age[g] = bit[g], 0
        elif kind == "sticking":
            p = 1.0 if gap[drawer] is None else 1 - (1 - u) ** gap[drawer]
            o = int(armed[drawer])
            armed[drawer], gap[drawer] = False, 0
        else:
            p, o = 0.5, int(rng.random() < 0.5)
        if t > 50 * N:               # skip the start, before first pulls
            s = stats[kind]
            s["n"] += 1
            s["opened"] += o
            s["err"] += (p - o) ** 2
            s["by_obs"][previous_obs][0] += 1
            s["by_obs"][previous_obs][1] += o
            s["by_obs"][previous_obs][2] += p
            s["by_obs"][previous_obs][3] += p * p
            key = (drawer, handle)
            if key in last and t - last[key][0] <= window:
                i = 0 if last[key][1] else 2
                s["after"][i] += 1
                s["after"][i + 1] += o
        last[(drawer, handle)] = (t, o)
        previous_obs = o
        for g in range(groups):      # the world's own step
            if rng.random() < h:
                bit[g] = not bit[g]
            if age[g] is not None:
                age[g] += 1
        for d in range(N // 2, 3 * N // 4):
            if not armed[d] and rng.random() < u:
                armed[d] = True
            if gap[d] is not None:
                gap[d] += 1
    return stats


parser = argparse.ArgumentParser()
parser.add_argument("--steps", type=int, default=600_000)
parser.add_argument("--seed", type=int, default=2)
parser.add_argument("--simulate", action="store_true",
                    help="also run the simulation and the checks that "
                         "depend on it")
args = parser.parse_args()

print("E0 item 5: the workshop at 16 drawers, closed forms")
c = closed_forms(16)
show("reliability, convention", c["convention"]["rel"], 0.50, places=2)
show("reliability, sticking", c["sticking"]["rel"], 0.52, places=2)
show("reliability, coin", c["coin"]["rel"], 0.50, places=2)
show("filter squared error, convention", c["convention"]["err"], 0.035,
     places=3)
show("filter squared error, sticking", c["sticking"]["err"], 0.17, places=2)
show("filter squared error, coin", c["coin"]["err"], 0.25, places=2)
show("filter squared error, overall", c["overall"]["err"], 0.123, places=3)
show("squared error with no history, overall", c["overall"]["const_err"],
     0.25, places=2)
show("D with no history, overall", c["overall"]["d_const"], 0.127, places=3)

if args.simulate:
    print("The same from a step-by-step simulation "
          f"({args.steps} steps, seed {args.seed})")
    sim = simulate(16, args.steps, args.seed)
    total = sum(s["n"] for s in sim.values())
    for kind in ("convention", "sticking", "coin"):
        s = sim[kind]
        show(f"reliability, {kind}", s["opened"] / s["n"], c[kind]["rel"],
             tol=0.01, ref="closed form")
        show(f"filter squared error, {kind}", s["err"] / s["n"],
             c[kind]["err"], tol=0.005, ref="closed form")
    show("filter squared error, overall",
         sum(s["err"] for s in sim.values()) / total, c["overall"]["err"],
         tol=0.005, ref="closed form")

print("E0 item 5: the larger sizes")
for N in (64, 256):
    cN = closed_forms(N)
    for kind in ("convention", "sticking", "overall"):
        show(f"N = {N}: filter squared error, {kind}", cN[kind]["err"],
             c[kind]["err"], tol=0.005, ref="within 0.005 of 16 drawers,")
    show(f"N = {N}: reliability, sticking", cN["sticking"]["rel"], 0.50,
         places=2)
# A convention revealed k steps ago still holds with probability
# (1 + (1 - 2h)^k)/2: iterate the two-state chain and compare.
h, same = 0.01, 1.0
ok = True
for k in range(1, 201):
    same = same * (1 - h) + (1 - same) * h
    ok = ok and abs(same - 0.5 * (1 + (1 - 2 * h) ** k)) < 1e-12
require("persistence formula matches the two-state chain for k up to 200", ok)

SHARES = (("convention", 0.86), ("sticking", 0.31), ("coin", 0.0))
print("E0 item 7: the share that history explains, for a constant answer")
for kind, doc_share in SHARES:
    show(f"closed form, {kind}", c[kind]["share"], doc_share, places=2)

if args.simulate:
    print("E0 item 7: the verdict statistics, by kind of drawer")
    # Predictable residual. At the reference setting a head reads the
    # current observation, the outcome of the previous step's pull. It
    # answers with the host's reliability given that observation, and
    # share = D / (D + the filter's squared error). The closed form above
    # is for a constant answer. The observation moves the answer only for
    # a sticking drawer, and little: it matters when the previous pull was
    # of the same drawer, one step in N.
    for kind, doc_share in SHARES:
        s = sim[kind]
        d_obs = 0.0
        for n_o, opened, sum_p, sum_pp in s["by_obs"]:
            answer = opened / n_o
            d_obs += sum_pp - 2 * answer * sum_p + n_o * answer * answer
        d_obs /= s["n"]
        share = d_obs / (d_obs + s["err"] / s["n"])
        show(f"share that history explains, {kind}", share, doc_share,
             tol=0.01)
        require(f"predictable residual {'fires' if doc_share else 'silent'}"
                f" for {kind} (share 0.1)", (share >= 0.1) == bool(doc_share))
    # Local consistency, window of 2N steps: among activations of a host
    # whose previous activation was at most 2N steps earlier and succeeded,
    # the share that succeed, against the host's reliability.
    fires = {"convention": True, "sticking": False, "coin": False}
    for kind in ("convention", "sticking", "coin"):
        s = sim[kind]
        after = s["after"][1] / s["after"][0]
        rel = s["opened"] / s["n"]
        show(f"success soon after a success, {kind}", after)
        require(f"local consistency {'fires' if fires[kind] else 'silent'}"
                f" for {kind} (margin 0.2)",
                (after - rel >= 0.2) == fires[kind])
    after_stick = sim["sticking"]["after"][1] / sim["sticking"]["after"][0]
    require("a sticking drawer is less likely to open soon after a success",
            after_stick < sim["sticking"]["opened"] / sim["sticking"]["n"])
    # Exhausted context: reliability given the current observation, which
    # is the outcome of the previous step's pull, whatever drawer it was.
    for kind in ("convention", "sticking", "coin"):
        s = sim[kind]
        rel = s["opened"] / s["n"]
        ratio = max(s["by_obs"][o][1] / s["by_obs"][o][0]
                    for o in (0, 1)) / rel
        show(f"largest ratio by the current observation, {kind}", ratio)
        require(f"exhausted context fires for {kind} (ratio 1.2)",
                0.1 <= rel <= 0.9 and ratio < 1.2)

print("E2 Q1: the arrival threshold, 5% of the no-history D at each size")
for N, doc in ((16, 0.0063), (64, 0.0064), (256, 0.0064)):
    show(f"threshold at {N} drawers",
         0.05 * closed_forms(N)["overall"]["d_const"], doc, places=4)

print("E2: hidden causes and parameter counts")
for N, doc in ((16, 6), (64, 24), (256, 96)):
    show(f"hidden causes at {N} drawers", N // 8 + N // 4, doc, places=6)
for G, doc in ((2, 32), (16, 18)):
    show(f"hidden causes at 64 drawers, groups of {G}", 32 // G + 16, doc,
         places=6)
N = 256
actions, cap = 2 * N, N // 2
show("heads in the bank", actions, 512, places=6)
show("features per head, a bias and the state source", 1 + cap, 129, places=6)
# History features of the residual test: the host's last outcome and
# the steps since, the previous action, and traces at two rates of each
# action and of each action paired with its observation.
history = 2 + actions + 2 * actions + 2 * (2 * actions)
show("residual-test weights, millions", actions * history / 1e6, 1.8,
     places=1)
cell_input = actions + 1 + 1         # previous action, observation, bias
show("trace cell: values in W", cap * cell_input, 65792, places=6)
show("trace cell: KiB per lane in FP32", cap * cell_input * 4 / 1024, 257,
     places=0)
pairs = actions * 2                  # previous action and new observation
show("item recursion, offset and own coefficient", pairs * cap * 2, 262144,
     places=6)
show("item recursion, full matrices, millions", pairs * cap * (cap + 1) / 1e6,
     17, places=0)

finish()
