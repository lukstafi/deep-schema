"""The rule of the series on finding, applied to times of arrival. Its numbers are in
settings.json. Reads and writes nothing."""
from statistics import median


def judge(rule, handed, found):
    """The verdict on finding from the arrival of each stream, None for a miss, on one grid.

    Checks stand at whole pulls, so one that is a doubling later can stand one pull past twice the
    earlier time. The allowance keeps this from deciding a tie. It is far below one step of any grid.
    """
    if len(handed) != rule["seeds"] or len(found) != rule["seeds"]:
        raise ValueError("MISMATCH number of streams")
    came = [[t for t in times if t is not None] for times in (handed, found)]
    medians = [median(times) if times else None for times in came]
    past = None if None in medians else medians[1] - rule["factor"]*medians[0]
    if len(came[0]) <= rule["most"]:
        verdict = "undecided"
    elif rule["seeds"] - len(came[1]) > rule["most"]:
        verdict = "fails"
    elif len(came[1]) <= rule["most"]:
        verdict = "no verdict"
    else:
        verdict = "fails" if past > rule["rounding"] else "holds"
    return dict(verdict=verdict, tie=past is not None and abs(past) <= rule["rounding"], arrivals=len(came[1]), median=medians[1],
                handed_arrivals=len(came[0]), handed_median=medians[0], ratio=None if past is None else medians[1]/medians[0])
