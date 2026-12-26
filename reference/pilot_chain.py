"""The pilot behind one figure in RESEARCH.md: chains on float/reset.

This is not a reference number. It is the one-seed run that the plan
quotes as stalling near 0.0018, kept so that the figure can be
reproduced or refuted. A chain of n predictions is given, not
discovered: y[1] answers "reset, see 1" and y[i+1] answers "float, then
y[i]". After a reset every y is a learned constant. After a float each
y is a learned linear function of the previous y. Each row is trained
by a plain one-step rule with a fixed step size.

The score is D on the reset question: the squared distance between
y[1] and the exact answer, averaged over a block of steps. Predictions
are scored and fed back as they come, with no clipping, as the
protocols specify. The original scratch run clipped them to the unit
interval. The block means agree with it to four decimals.

Run: python3 reference/pilot_chain.py          (about fifteen seconds)
     python3 reference/pilot_chain.py --quick
"""

import argparse
import hashlib
import random


def exact_answers(count):
    dist = [0.0] * 4 + [1.0]
    out = []
    for _ in range(count):
        out.append(dist[4])
        new = [0.0] * 5
        for s, p in enumerate(dist):
            new[max(s - 1, 0)] += p / 2
            new[min(s + 1, 4)] += p / 2
        dist = new
    return out


def run(n, steps, alpha, seed=0, blocks=5, stats=None):
    """Block means of D for a chain of n. Features after a reset are
    (1, 0, 0..0); after a float they are (0, 1, y[1..n])."""
    stream = bytearray()
    resets = 0
    rng = random.Random(seed)
    p = exact_answers(60)
    state, k = 4, None               # k: floats since the last reset
    W = [[0.0] * (2 + n) for _ in range(n)]
    x = [0.0, 1.0] + [0.5] * n
    y = [0.5] * n
    acc, cnt, out = 0.0, 0, []
    for t in range(steps):
        reset = rng.random() < 0.5
        if k is not None:
            acc += (y[0] - p[min(k, 59)]) ** 2
            cnt += 1
        if reset:
            o, state, k = int(state == 4), 4, 0
        else:
            o = 0
            left = rng.random() < 0.5
            state = max(state - 1, 0) if left else min(state + 1, 4)
            if k is not None:
                k += 1
        if stats is not None:
            stream.append(2 * int(reset) + o)
            resets += reset
        x_next = [1.0, 0.0] + [0.0] * n if reset else [0.0, 1.0] + y
        y_next = [sum(w * v for w, v in zip(row, x_next)) for row in W]
        if reset:
            # y[1] predicted this reset's observation from x.
            err = o - sum(w * v for w, v in zip(W[0], x))
            W[0] = [w + alpha * err * v for w, v in zip(W[0], x)]
        else:
            # y[i+1] predicted the value y[i] takes after this float.
            for i in range(1, n):
                err = y_next[i - 1] - sum(w * v for w, v in zip(W[i], x))
                W[i] = [w + alpha * err * v for w, v in zip(W[i], x)]
        x, y = x_next, y_next
        if (t + 1) % (steps // blocks) == 0:
            out.append(acc / cnt)
            acc, cnt = 0.0, 0
    if stats is not None:
        stats.update(stream_digest_md5=hashlib.md5(stream).hexdigest(),
                     parameters=n * (n + 2), updates=resets + (n - 1) * (steps - resets))
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--quick", action="store_true",
                        help="a tenth of the steps")
    args = parser.parse_args()
    scale = 10 if args.quick else 1

    print("D on the reset question, block means. For comparison: 0.0739 for")
    print("a constant answer, 0.0021 reading the previous action, 0.0012 for")
    print("the best single item, zero for an exact chain of four.")
    for n, alpha, steps in ((1, 0.05, 300_000), (4, 0.05, 300_000),
                            (1, 0.005, 1_500_000), (2, 0.005, 1_500_000),
                            (4, 0.005, 1_500_000), (4, 0.02, 1_500_000)):
        blocks = run(n, steps // scale, alpha)
        print(f"  chain {n}, step size {alpha}, {steps // scale} steps: "
              + " ".join(f"{v:.5f}" for v in blocks), flush=True)
