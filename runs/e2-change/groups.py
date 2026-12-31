"""When did the last new group get its first item? Writes groups.csv from the records of the series
and trains nothing. Run from the top of the repository.

A row has an arm that finds its items, at one size. left_out counts the streams on which some new
group never got an item. last_median is the pull after the change at which the last new group got
its first one, as the median over all streams. A stream on which a group was left out counts as
later than any other, so a blank means that this happened on half of the streams or more.

It writes that one fixed path, by the writer of tables.py and on the terms that study.py states
for this folder. tables.py itself is frozen for another study, so this is no column there."""
from math import inf
from statistics import median

import tables


def last(n, r):
    """The pull after the change at which every new group has had an item. Infinite if one never has."""
    names, _, new = tables.structure(n, r["places"])
    before = r["before"]
    change, earlier = (before["head_updates"], before["growth"]["events"]) if before else (0, [])
    first = {}
    for event in r["growth"]["events"]:
        if event not in earlier:
            first.setdefault(new[event[1]], event[0] - change)
    return max(first.get(i, inf) for i, name in enumerate(names) if name == "convention")


def summarise(times):
    middle = median(times)
    return dict(streams=len(times), left_out=times.count(inf), last_median=None if middle == inf else middle)


def main():
    runs, commits = tables.collect("series")
    tables.frozen(commits)
    times = {}
    order = list(tables.arms)
    for (n, _, arm), r in sorted(runs.items(), key=lambda own: (own[0][0], order.index(own[0][2]))):
        if tables.arms[arm]["source"] in ("found", "lean"):
            times.setdefault((n, arm), []).append(last(n, r))
    tables.write("groups.csv", [dict(drawers=n, arm=arm, **summarise(own)) for (n, arm), own in times.items()])


if __name__ == "__main__":
    main()
