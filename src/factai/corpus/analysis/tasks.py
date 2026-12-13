"""The three computations on the text of a document, as calls a process of the pool runs.

Each takes and returns plain values, which can be sent between processes. Nothing
here reads a file: the text is given, and what comes back has the reserved text hidden.
"""

import json
from typing import NamedTuple

from factai.packs import (
    Candidate,
    CandidateKind,
    InvalidTree,
    ParseRefused,
    detect,
    named_units,
    verify,
)

from ..canonical import canonical_text, fingerprint_of, text_fingerprint
from ..keys import unit_key
from ..model import FormatReason
from ..obscuring import Lines, Obscurer, numbered
from ..structure import FORMATS_BY_NAME, Structure, as_plain_text, from_text, to_text

# A reserved stretch as it is sent and kept: start, end, kind.
Found = tuple[int, int, str]


class Obscured(NamedTuple):
    """A document with its reserved text hidden, ready to be kept."""

    format: str
    reason: str | None
    fingerprint: str
    # The text of the document in its hidden form.
    text: str
    # The text that lists its units: names, positions in the hidden form, fingerprints.
    units: str


def detected(text: str) -> list[Found]:
    """Return the reserved stretches of a text, in its order."""
    return [(one.start, one.end, one.kind.value) for one in detect(text)]


def parsed(text: str, format_name: str) -> str:
    """Return the tree of a document as the text that is kept.

    A text that is not written in the format, or a tree the format got wrong, gives
    the tree of a plain text with the reason.
    """
    made_by = FORMATS_BY_NAME[format_name]
    try:
        root = made_by.parse(text)
        verify(root, len(text), made_by)
    except ParseRefused:
        return to_text(as_plain_text(len(text), FormatReason.PARSE_ERROR))
    except InvalidTree:
        return to_text(as_plain_text(len(text), FormatReason.ERROR))
    return to_text(Structure(format_name, None, root))


def obscured(text: str, path: str, structure: str, found: list[Found]) -> Obscured:
    """Name the units of a document and hide its reserved text."""
    tree = from_text(structure)
    reserved = numbered(
        [Candidate(start, end, CandidateKind(kind)) for start, end, kind in found]
    )
    units = named_units(tree.root, text, reserved, FORMATS_BY_NAME[tree.format])
    if len({unit.name for unit in units}) != len(units):
        # Two units with one name: a fault of the format, and no key may repeat.
        tree = as_plain_text(len(text), FormatReason.DUPLICATE_KEY)
        units = named_units(tree.root, text, reserved, FORMATS_BY_NAME[tree.format])
    obscurer = Obscurer(text, reserved)
    lines = Lines(text)
    listed = []
    identity = []
    for unit in units:
        stretch = obscurer.of(unit.span.start, unit.span.end)
        first_line, last_line = lines.of(unit.span.start, unit.span.end)
        listed.append(
            [
                unit.name,
                unit.subtype,
                unit.container,
                stretch.start,
                stretch.end,
                stretch.dropped_after_first,
                stretch.dropped_at_end,
                text_fingerprint(stretch.text),
                first_line,
                last_line,
                stretch.all_reserved,
                stretch.first_reserved,
                stretch.reserved_count,
                # What the size of the unit needs, so that its text is not read for it.
                len(stretch.text),
                stretch.text.endswith("\n"),
            ]
        )
        identity.append([unit_key(path, unit.name), stretch.start, stretch.end])
    described = {"text": text_fingerprint(obscurer.document), "units": identity}
    return Obscured(
        format=tree.format,
        reason=None if tree.reason is None else tree.reason.value,
        fingerprint=fingerprint_of(described),
        text=obscurer.document,
        units=canonical_text(
            {"reserved": [list(one) for one in found], "units": listed}
        ),
    )


def listed_units(units: str) -> tuple[list[Found], list[list[object]]]:
    """Read back the text that lists the units of a document."""
    kept = json.loads(units)
    return [(start, end, kind) for start, end, kind in kept["reserved"]], kept["units"]
