"""A unit of the state with its text."""

from factai import knowledge
from factai.corpus import StateReader, Unit
from factai.view.report import UnitReport

from .naming import NotForShow, unit_key
from .opening import Opened
from .unit_text import unit_text


def show(opened: Opened, written: str, most_lines: int | None) -> UnitReport:
    """Raise NotForShow, NoSuchUnit, NotADocument, UnitsAmbiguous or FolderNotUnit."""
    try:
        knowledge.named(written)
    except knowledge.NotAName:
        reader = StateReader(opened.state, opened.archive)
        return _unit(
            opened, reader, unit_key(opened.state, reader, written), most_lines
        )
    # What the archive records is opened with why: show reads the state.
    raise NotForShow


def _unit(
    opened: Opened, reader: StateReader, key: str, most_lines: int | None
) -> UnitReport:
    unit = reader.unit(key)
    if unit is None:
        # The key came from the units of the state.
        raise LookupError(key)
    text = unit_text(opened.state, reader, unit)
    if text.shown is None:
        return UnitReport(unit, None, None, text.outcome, text.reason, most_lines)
    return UnitReport(
        unit, text.shown, text.tokens, "shown", None, most_lines, _indent(reader, unit)
    )


def _indent(reader: StateReader, unit: Unit) -> str:
    """The blanks before a unit on its first line, so that its lines keep their columns."""
    if unit.interval is None:
        return ""
    text = reader.hidden_text(unit.document)
    start = unit.interval[0]
    before = text[text.rfind("\n", 0, start) + 1 : start]
    return before if before.strip(" \t") == "" else ""
