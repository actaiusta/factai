"""The place a citation says its text is in: a reading that was made, or one unit of the state."""

from factai.corpus import State, StateReader, Unit, abbreviates

from .elements import Asked
from .model import HintState
from .shown import Place, Seen, Shown

_NAME_SEPARATOR = "::"


class Hint:
    """The place a citation names, when it exists: it narrows the search, and binds nothing."""

    def __init__(self, reading: int | None = None, unit: Unit | None = None) -> None:
        self.reading = reading
        self.unit = unit

    def holds(self, place: Place, seen: list[Seen]) -> bool:
        """Tell whether a place of the shown text is in the reading or in the unit named."""
        if self.reading is not None:
            return any(one.reading.number == self.reading for one in seen)
        unit = self.unit
        if unit is None or unit.interval is None or unit.document != place.document:
            return False
        return unit.interval[0] <= place.start and place.end <= unit.interval[1]


class Hints:
    """Settles what the citations of one reply name."""

    def __init__(self, shown: Shown, state: State, reader: StateReader) -> None:
        self._shown = shown
        self._state = state
        self._reader = reader
        self._named: dict[str, Unit | None] = {}

    def of(self, asked: Asked) -> tuple[HintState, Hint | None]:
        """Return whether a citation names a place that exists, and the place."""
        if not asked.hinted:
            return HintState.ABSENT, None
        if asked.reading is not None and asked.reading in self._shown.by_number:
            return HintState.VALID, Hint(reading=asked.reading)
        if asked.unit is not None:
            unit = self._unit(asked.unit)
            if unit is not None:
                return HintState.VALID, Hint(unit=unit)
        return HintState.INVALID, None

    def _unit(self, written: str) -> Unit | None:
        if written not in self._named:
            self._named[written] = self._one_unit(written)
        return self._named[written]

    def _one_unit(self, written: str) -> Unit | None:
        """Return the unit a text names, whole or short, if it names one and only one."""
        whole = self._reader.unit(written)
        if whole is not None:
            return whole
        path, separator, _ = written.partition(_NAME_SEPARATOR)
        keys: list[str] = []
        for document in self._state.documents:
            units = self._reader.units(document.path)
            # With the name of a unit, what precedes it must name the document.
            if separator and not abbreviates(path, units[0].key):
                continue
            keys.extend(unit.key for unit in units if abbreviates(written, unit.key))
            if len(keys) > 1:
                return None
        return self._reader.unit(keys[0]) if keys else None
