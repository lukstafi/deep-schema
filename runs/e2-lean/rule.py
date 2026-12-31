"""The two answers of the series, from the verdicts that the rule for Q3 gives on its arms. The
words are explained in settings.json. Reads and writes nothing."""


def answers(kept, weeded, apart):
    """Kept and weeded say whether each arm recovers as well as the fresh start: yes, no or
    undecided. Apart is the kept arm against the weeded one. Where the arms are not judged, neither
    question is answered and this is not asked."""
    if kept == "yes":
        return weeded, "no"
    if weeded == "no":
        return weeded, "does not arise"
    if "undecided" in (kept, weeded):
        return weeded, "undecided"
    return weeded, "yes" if apart == "slower" else "not shown"


def met(first, second):
    return first in ("yes", "no") and second in ("yes", "no", "does not arise")
