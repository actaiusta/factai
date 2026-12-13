"""Whether the key of a unit stays when its text does not change, between two states of a document."""

from collections.abc import Mapping
from dataclasses import dataclass

from factai.corpus.analysis.tasks import detected, listed_units, obscured, parsed
from factai.corpus.keys import unit_key
from factai.packs import format_of

# The formats whose keys the evaluation measures.
MEASURED = ("python", "markdown")


@dataclass(frozen=True)
class Counted:
    """Units whose text is the same in both states, and those of them whose key changed."""

    units: int
    changed: int


@dataclass(frozen=True)
class Stability:
    """The keys of one corpus along the commits before its revision, by format."""

    commits: int
    counted: Mapping[str, Counted]


@dataclass(frozen=True)
class _Unit:
    key: str
    container: str | None
    text: str


def compared(path: str, parent: str, child: str) -> tuple[str, Counted] | None:
    """Compare the keys of a document in a commit with those in its first parent.

    A unit counts when its text is found exactly once in each state and the unit with
    that text in the commit has a container with the same key. None for a document
    whose format is not measured.
    """
    form = format_of(path, parent.split("\n", 1)[0]).name
    if form not in MEASURED or form != format_of(path, child.split("\n", 1)[0]).name:
        return None
    whole_before, before = _units(path, parent, form)
    whole_after, after = _units(path, child, form)
    by_text: dict[str, list[_Unit]] = {}
    for unit in after:
        by_text.setdefault(unit.text, []).append(unit)
    units = changed = 0
    for unit in before:
        if not unit.text or whole_before.count(unit.text) != 1:
            continue
        if whole_after.count(unit.text) != 1:
            continue
        found = [
            one for one in by_text.get(unit.text, ()) if one.container == unit.container
        ]
        if not found:
            continue
        units += 1
        changed += found[0].key != unit.key
    return form, Counted(units, changed)


def _units(path: str, text: str, form: str) -> tuple[str, list[_Unit]]:
    """Return the text with the reserved text hidden, and its units in it."""
    hidden = obscured(text, path, parsed(text, form), detected(text))
    _, listed = listed_units(hidden.units)
    keys = [
        unit_key(path, str(one[0]) if one[0] is not None else None) for one in listed
    ]
    return hidden.text, [
        _Unit(
            keys[index],
            None if one[2] is None else keys[int(str(one[2]))],
            hidden.text[int(str(one[3])) : int(str(one[4]))],
        )
        for index, one in enumerate(listed)
    ]
