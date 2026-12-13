"""Whether what a decayed finding cites is still where it was, in the state it is looked at in."""

from collections.abc import Sequence

from factai.corpus import NothingToShow, StateReader
from factai.findings import Anchor


def cited_in_place(anchors: Sequence[Anchor], reader: StateReader) -> bool:
    """Return whether the unit of every anchor holds the anchored text at its interval.

    The text is compared as the current protection rules hide it, so a text kept with
    earlier rules is not in place, and nothing of it comes out but this answer.
    """
    return all(_in_place(anchor, reader) for anchor in anchors)


def _in_place(anchor: Anchor, reader: StateReader) -> bool:
    unit = reader.unit(anchor.unit)
    if unit is None:
        return False
    try:
        text = reader.text(unit).text
    except NothingToShow:
        # Excluded, not readable, or all reserved: nothing of it is there to cite.
        return False
    start, end = anchor.interval
    return text[start:end] == anchor.text
