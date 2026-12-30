"""Every item's learning again from the stream, in Python and without the OCaml code, to see
what the learner's records leave out: how far an item is from the exact belief by the time since
the last pull of its cause, and how many examples each of its lines had.

An item starts to learn at its look. From then on its answer v follows one line per pull,
v <- a + b*v kept between 0 and 1. A pull that the look chose has a line of its own for each
outcome. All other pulls share one. A pull of the item's own handle is a label for the line of
the pull before it, with the answer from before that pull as input. The shared line is fitted by
least squares and the others by steps of 0.1/(1 + k/1000) at their k-th label. Lines change at
labels only, so between two pulls of the cause the answer has a closed form.

Nothing here is trusted on its own word. An item whose shared line or number of labels differs
from the learner's record is refused. So is one whose error differs in any block of the finer grid
that begins after its look, or in the final block. A block before the look or across it is not
compared.

How near is near enough depends on the size. At 16 and 64 drawers six digits agree. At 256 an
item for a sticking drawer can pass a stretch, around four million pulls, in which its shared
line has a slope near or above one and blows up rounding. That is so in the learner too. Its own
code, run alone on the 192 such items of the look, repeats every error in the records to 14
digits. With each answer moved by one unit in its last place, it moves the errors by less than one
part in 10^10 in blocks before 2,500,000 pulls, by up to 79% between 2,896,309 and 5,792,619, and
by up to 6.4% from 6,888,623 on. A line moved by at most 0.000006. The limits below follow
from that. In the middle stretch they hold single items hardly at all. But most items never blow
up, so in every block half of an arm's items must also agree to six digits.
"""
from array import array
from bisect import bisect_left
from math import isclose
from statistics import median
import sys

block = 10000
edges = (.25, .5, 1, 2, 4)
bins = ("to N/4", "to N/2", "to N", "to 2N", "to 4N", "over 4N")


def part(n, action):
    """The number of a handle's cause and the pulls that touch it, None and no pulls for a coin."""
    drawer = action//2
    if drawer < n//2:
        return drawer//4, range(8*(drawer//4), 8*(drawer//4) + 8)
    if drawer < 3*n//4:
        return n//8 + drawer - n//2, range(2*drawer, 2*drawer + 2)
    return None, range(0)


def pulls(n, data):
    """The packed pairs as numbers, one byte each up to 64 drawers and two above."""
    out = array("B" if n <= 64 else "H", data)
    if sys.byteorder != "little" and n > 64:
        out.byteswap()
    return out


def places(n, stream):
    """The steps at which each pair of action and outcome came."""
    out = [array("I") for _ in range(4*n)]
    add = [a.append for a in out]
    for t, p in enumerate(stream):
        add[p](t)
    return out


def between(times, low, high):
    """How many of these steps lie from low up to but not including high."""
    return bisect_left(times, high) - bisect_left(times, low)


def after(v, k, a, b):
    """The answer k steps on, from an answer in the unit interval."""
    if k == 0:
        return v
    if 0 < b < 1:
        # The answer moves one way only, so an end of the interval, once reached, holds it.
        rest = a/(1 - b)
        return min(1., max(0., rest + b**k*(v - rest)))
    for _ in range(k):
        v = min(1., max(0., a + b*v))
    return v


def belief(n, host, action, obs):
    """Start and factor of the exact chance that the host opens, k steps after this pull."""
    if host//2 >= n//2:
        return -1., 1 - 1/n, 1.
    side = (host ^ host//2 ^ action ^ action//2) & 1
    return (.5 if (obs == 1) == (side == 0) else -.5), 1 - .32/n, .5


def spans(windows, blocks):
    """Disjoint stretches that cover all windows and blocks."""
    out = []
    for low, high in sorted([*windows, *((b, b + block) for b in blocks)]):
        if out and low <= out[-1][1]:
            out[-1][1] = max(out[-1][1], high)
        else:
            out.append([low, high])
    return out


def item(n, stream, where, record, windows, blocks):
    """Learn one item again. For each window give a row per bin of the time since the last pull:
    steps, squared error, sum of answers and sum of exact beliefs, and the labels that each of its
    own lines had by the window's end. For each block give the mean squared error. All count the
    steps after the look only."""
    host, start, steps = record["host"], record["looked"], len(stream)
    chosen, true = {*record["selected"]}, part(n, host)[1]
    events = sorted(t for a in chosen | {*true, host} for p in (2*a, 2*a + 1) for t in where[p][bisect_left(where[p], start+1):])
    lines = {p: [.5, 0., 0] for a in chosen for p in (2*a, 2*a + 1)}
    a, b, labels, cov = .5, 0., 0, (10., 0., 10.)
    v = previous = .5
    at, ends = start, [e*n for e in edges]
    # The exact belief needs the last pull of the cause, which may lie before the look.
    last = max(((where[p][i-1], p) for q in true for p in (2*q, 2*q + 1) if (i := bisect_left(where[p], start+1))), default=None)
    size, rate, base = belief(n, host, last[1]//2, last[1] % 2) if last else (0., 1., .5)
    seen = last[0] if last else start
    tables = [[[0, 0., 0., 0.] for _ in bins] for _ in windows]
    sums, had = [0.]*len(blocks), [None]*len(windows)
    todo = [s for s in spans(windows, blocks) if s[1] > start]
    events.append(steps)
    for t in events:
        for i, (_, end) in enumerate(windows):
            if had[i] is None and end <= t:
                had[i] = [line[2] for line in lines.values()]
        while todo and todo[0][1] <= at:
            todo.pop(0)
        for span in todo:
            if span[0] >= t:
                break
            low, high = max(at, span[0]), min(t, span[1])
            answers, truths = [], []
            # The world has moved once by the first answer after a pull.
            w, truth = after(v, low - at, a, b), size*rate**(low - seen + 1)
            for _ in range(low, high):
                answers.append(w)
                truths.append(base + truth)
                w = a + b*w
                w = 0. if w < 0 else 1. if w > 1 else w
                truth *= rate
            for i, s in enumerate(blocks):
                if s < high and s + block > low:
                    cut = slice(max(s, low) - low, min(s + block, high) - low)
                    sums[i] += sum((x - y)**2 for x, y in zip(answers[cut], truths[cut]))
            for table, (first, end) in zip(tables, windows):
                if first < high and end > low:
                    for u in range(max(first, low), min(end, high)):
                        x, y, row = answers[u-low], truths[u-low], table[bisect_left(ends, u - seen + 1)]
                        row[0] += 1
                        row[1] += (x - y)**2
                        row[2] += x
                        row[3] += y
        if t == steps:
            break
        gap = t - 1 - at
        x, now = (previous, v) if gap == 0 else (after(v, gap-1, a, b), after(v, gap, a, b))
        pair, before = stream[t], stream[t-1]
        if pair//2 == host:
            obs, line = pair % 2, lines.get(before)
            if line is None:
                p, q, r = cov
                u, w = p + q*x, q + r*x
                den = 1 + u + w*x
                miss = obs - (a + b*x)
                a, b, cov = a + u/den*miss, b + w/den*miss, (p - u*u/den, q - u*w/den, r - w*w/den)
                labels += 1
            else:
                line[2] += 1
                change = .1/(1 + line[2]/1000)*(obs - (line[0] + line[1]*x))
                line[0] += change
                line[1] += change*x
        own = lines.get(pair)
        c, d = own[:2] if own else (a, b)
        v, previous, at = min(1., max(0., c + d*now)), now, t
        if pair//2 in true:
            size, rate, base = belief(n, host, pair//2, pair % 2)
            seen = t
    return dict(line=[a, b], labels=labels, own=[line[2] for line in lines.values()], windows=tables, had=had, errors=[s/block for s in sums])


def room(n, at):
    """How far an item's error in the block at this step may be off, as a part of it."""
    if n <= 64 or at < 2500000:
        return 1e-6
    return 1. if at < 6500000 else .1


def agree(n, record, again, saved):
    """Hold an item against the learner's own record of it. Return how far each error is off."""
    line = dict(rel_tol=0, abs_tol=1e-5) if n > 64 else dict(rel_tol=1e-6, abs_tol=1e-9)
    if not all(isclose(x, y, **line) for x, y in zip(record["line"], again["line"], strict=True)):
        raise ValueError(f"MISMATCH line of item {record['host']}")
    if again["labels"] + sum(again["own"]) != record["trained"]:
        raise ValueError(f"MISMATCH labels of item {record['host']}")
    off = {}
    for (at, true), own in zip(saved.items(), again["errors"], strict=True):
        off[at] = abs(own - true)/true
        if off[at] > room(n, at):
            raise ValueError(f"MISMATCH error of item {record['host']} at {at}")
    return off


def mostly(offs):
    """In every block half of the items agree to six digits."""
    for at in {at for off in offs for at in off}:
        if median(off[at] for off in offs if at in off) > 1e-6:
            raise ValueError(f"MISMATCH most items at {at}")


def watched(n, stream, where, record):
    """The fewest examples of a pull that matters, by its last outcome, among an item's watched
    labels. This is what its look had to go on. The window is an eighth of the actions."""
    host, end = record["host"], record["looked"]
    labels = sorted(t for p in (2*host, 2*host + 1) for t in where[p][bisect_left(where[p], record["born"]+1):bisect_left(where[p], end+1)])
    counts = {p: 0 for a in part(n, host)[1] for p in (2*a, 2*a + 1)}
    for t in labels:
        for a in part(n, host)[1]:
            last = max(((where[p][i-1], p) for p in (2*a, 2*a + 1) if (i := bisect_left(where[p], t))), default=None)
            if last and t - last[0] <= n//4:
                counts[last[1]] += 1
    return min(counts.values(), default=None)
