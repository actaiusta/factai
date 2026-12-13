"""What a unit of the state has to show: its text and size, or why it has none."""

from dataclasses import dataclass

from factai.corpus import NothingToShow, ShownText, State, StateReader, Unit
from factai.reading import size_as_reading

# The size of a unit is estimated as the first reading of an observation.
_AS_READING = 1


@dataclass(frozen=True)
class UnitText:
    shown: ShownText | None
    tokens: int | None
    # shown, excluded or unavailable, with the reason of the last two.
    outcome: str
    reason: str | None


def unit_text(state: State, reader: StateReader, unit: Unit) -> UnitText:
    refused = _refused(state, unit)
    if refused is not None:
        return refused
    try:
        shown = reader.text(unit)
    except NothingToShow:
        return _UNAVAILABLE
    return UnitText(shown, size_as_reading(unit, _AS_READING), "shown", None)


def unit_size(state: State, unit: Unit) -> UnitText:
    """What unit_text gives but the text, which is not read."""
    refused = _refused(state, unit)
    if refused is not None:
        return refused
    return UnitText(None, size_as_reading(unit, _AS_READING), "shown", None)


_UNAVAILABLE = UnitText(None, None, "unavailable", "reserved")


def _refused(state: State, unit: Unit) -> UnitText | None:
    document = state.document(unit.document)
    if document is None:
        # The unit came from the documents of the state.
        raise LookupError(unit.key)
    if document.exclusion is not None:
        return UnitText(None, None, "excluded", document.exclusion.value)
    if not document.readable or not unit.has_text:
        return _UNAVAILABLE
    return None
