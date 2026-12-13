"""The units of one document, to find the innermost one that holds a stretch of its text."""

from bisect import bisect_right
from collections.abc import Sequence

from factai.corpus import Unit


class UnitsOfDocument:
    """The units of a document that is read that have a text, in the order of the text.

    A unit all of whose text is reserved holds no stretch: what the model saw there
    is a placeholder of the unit around it.
    """

    def __init__(self, units: Sequence[Unit]) -> None:
        self._units = [
            unit for unit in units if unit.has_text and unit.interval is not None
        ]
        self._starts = [_interval(unit)[0] for unit in self._units]
        self._by_key = {unit.key: unit for unit in self._units}
        # Every place where a unit starts or ends: between two of them, in order, the
        # units that hold a character are the same.
        self._edges = sorted({edge for unit in self._units for edge in _interval(unit)})

    def innermost(self, start: int, end: int) -> Unit | None:
        """Return the innermost unit whose text holds a stretch; None if there is none."""
        index = bisect_right(self._starts, start) - 1
        # The last unit that starts before the stretch, then the units it is in.
        unit = self._units[index] if index >= 0 else None
        while unit is not None and _interval(unit)[1] < end:
            unit = self._by_key.get(unit.container or "")
        return unit

    def edge_after(self, place: int) -> int | None:
        """Return the first place after one where a unit starts or ends."""
        index = bisect_right(self._edges, place)
        return self._edges[index] if index < len(self._edges) else None


def _interval(unit: Unit) -> tuple[int, int]:
    if unit.interval is None:
        raise LookupError("a unit of a document that is read has its stretch")
    return unit.interval
