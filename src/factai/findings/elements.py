"""The elements of a reply: which are claims, and what each citation says before it is looked for."""

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass

from .model import Detail, Need, NeedKind, Pertinence, UnreadableElement

# No more digits than a number of readings can have: a longer one names none.
_READING = re.compile(r"R([1-9][0-9]{0,8})")


@dataclass(frozen=True)
class Asked:
    """A citation that can be looked for."""

    written: str
    quote: str
    # Where the model says the text is: the number of a reading, or what it wrote
    # as a unit. One at most; None when the citation names no place or no such one.
    reading: int | None = None
    unit: str | None = None
    # Whether it named a place at all.
    hinted: bool = False


@dataclass(frozen=True)
class Refused:
    """A citation that cannot be looked for, with what it lacks."""

    written: str
    need: Need


@dataclass(frozen=True)
class Draft:
    """A claim as it is written, before its citations are looked for."""

    number: int
    statement: str
    consequence: str
    citations: tuple[Asked | Refused, ...]
    pertinence: Pertinence | None


def as_json(value: object) -> str:
    """Return a value of the reply as a JSON text, as the model wrote it but for the spaces."""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def drafted(elements: Sequence[object]) -> tuple[Draft | UnreadableElement, ...]:
    """Number the elements of a reply and tell the claims from the rest."""
    found: list[Draft | UnreadableElement] = []
    for number, element in enumerate(elements, start=1):
        if not isinstance(element, dict) or type(element.get("statement")) is not str:
            found.append(UnreadableElement(number, as_json(element)))
            continue
        consequence = element.get("consequence")
        citations = element.get("citations")
        found.append(
            Draft(
                number=number,
                statement=element["statement"],
                consequence=consequence if type(consequence) is str else "",
                citations=tuple(
                    _citation(one)
                    for one in (citations if isinstance(citations, list) else ())
                ),
                pertinence=_pertinence(element.get("pertinence")),
            )
        )
    return tuple(found)


def _pertinence(written: object) -> Pertinence | None:
    if type(written) is str and written in (one.value for one in Pertinence):
        return Pertinence(written)
    return None


def _citation(written: object) -> Asked | Refused:
    text = as_json(written)
    if not isinstance(written, dict):
        return Refused(text, Need(NeedKind.SOURCE, Detail.MALFORMED_CITATION))
    quote = written.get("quote")
    if type(quote) is not str:
        # The first that applies: a citation of evidence, which this version never
        # shows; a whole unit, which does not say which text supports the claim.
        if "evidence" in written:
            return Refused(text, Need(NeedKind.SOURCE, Detail.UNKNOWN_IDENTIFIER))
        if "unit" in written:
            return Refused(
                text, Need(NeedKind.PRECISE_QUOTE, Detail.UNIT_WITHOUT_QUOTE)
            )
        return Refused(text, Need(NeedKind.SOURCE, Detail.MALFORMED_CITATION))
    if "reading" in written:
        # When a citation names both, the reading is the place it was copied from.
        named = written["reading"]
        match = _READING.fullmatch(named) if type(named) is str else None
        number = int(match[1]) if match else None
        return Asked(text, quote, reading=number, hinted=True)
    if "unit" in written:
        unit = written["unit"]
        return Asked(text, quote, unit=unit if type(unit) is str else None, hinted=True)
    return Asked(text, quote)
