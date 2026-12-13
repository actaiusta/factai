"""The block of a finding: the same in `findings` and in `ask`; and the line that points to it."""

from collections.abc import Mapping, Sequence

from factai.corpus import path_of, without_source
from factai.findings import Anchor, Note, Pertinence
from factai.knowledge import KnownFinding, Place, Withheld, consequences
from factai.view.observations import also_holding
from factai.view.ordering import decay_reasons, pertinence_in, pertinence_of
from factai.view.text import first_line, shortened, written_lines

from .lines import Line, Piece, Style, joined

WITHHELD = "(text withheld: recorded with earlier protection rules)"
NOTES = {
    Note.RESERVED_TEXT: "reserved text: not seen by the model",
    Note.HINT_DIFFERS: "cited from another reading",
}
_BODY = "    "
# A consequence goes on two spaces further, under its text rather than its marker.
_CONSEQUENCE_ON = _BODY + "  "
# Between the place of an anchor and its text, at the least.
_GAP = 3


def finding_blocks(
    findings: Sequence[KnownFinding],
    names: Mapping[str, str],
    *,
    decayed: bool = False,
    with_consequences: bool = True,
    observation: str | None = None,
    order: Sequence[str] = (),
    column: int | None = None,
) -> list[Line]:
    """Return the blocks of findings: with the reasons in place of the consequences, if decayed.

    ``names`` gives the short name of every finding and observation. Without
    consequences, as where each observation says its own. Under an ``observation``,
    each finding has the pertinence it has there and names the others that hold it,
    in ``order``, the order the observations were made. ``column`` is where the text
    of the anchors starts, when it is shared with other blocks of the same output.
    """
    places = [_places(finding) for finding in findings]
    if column is None:
        column = anchor_column(findings)
    lines: list[Line] = []
    for finding, of_anchors in zip(findings, places, strict=True):
        lines.append(_header(finding, names, observation, order))
        if isinstance(finding.statement, Withheld):
            lines.append((Piece(_BODY + WITHHELD, Style.QUIET),))
        else:
            lines.extend(continued(shortened(finding.statement), _BODY))
        if decayed:
            lines.append(_reasons(finding))
        elif with_consequences:
            for consequence in consequences(finding):
                marker = (
                    Piece(_BODY + "→ (model, not verified · ", Style.QUIET),
                    Piece(names[consequence.observation], Style.NAME),
                    Piece(") ", Style.QUIET),
                )
                first, *rest = shortened(consequence.text).split("\n")
                lines.append((*marker, Piece(first)))
                lines.extend((Piece(_CONSEQUENCE_ON + line),) for line in rest)
        lines.extend(_anchors(finding, of_anchors, column))
    return lines


def anchor_column(findings: Sequence[KnownFinding]) -> int:
    """Where the text of the anchors starts: three spaces after the longest place."""
    return (
        max((len(place) for one in findings for place in _places(one)), default=0)
        + _GAP
    )


def seen_lines(
    finding: KnownFinding, names: Mapping[str, str], observation: str, whole: str
) -> list[Line]:
    """A finding written whole under another observation: its name, then its statement."""
    lines: list[Line] = [
        (
            Piece("["),
            Piece(names[finding.id], Style.NAME),
            Piece("] "),
            *_pertinence(pertinence_in(finding, observation)),
            Piece("see ", Style.KEYWORD),
            Piece(names[whole], Style.NAME),
        )
    ]
    if isinstance(finding.statement, Withheld):
        lines.append((Piece(_BODY + WITHHELD, Style.QUIET),))
    else:
        lines.extend(continued(shortened(finding.statement), _BODY))
    return lines


def anchor_lines(anchor: Anchor) -> str:
    """The lines of an anchor as recorded: `158` or `759-761`."""
    return written_lines(anchor.lines)


def _header(
    finding: KnownFinding,
    names: Mapping[str, str],
    observation: str | None,
    order: Sequence[str],
) -> Line:
    pertinence = (
        pertinence_of(finding)
        if observation is None
        else pertinence_in(finding, observation)
    )
    pieces = [
        Piece("["),
        Piece(names[finding.id], Style.NAME),
        Piece("] "),
        *_pertinence(pertinence),
        Piece("reading", Style.KEYWORD),
    ]
    if observation is not None:
        others = also_holding(finding, observation, order)
        if others:
            pieces.append(Piece(" · also ", Style.KEYWORD))
            pieces.extend(joined((Piece(names[one], Style.NAME),) for one in others))
    return tuple(pieces)


def _pertinence(pertinence: Pertinence | None) -> tuple[Piece, ...]:
    if pertinence is None:
        return ()
    return (Piece(pertinence.value, Style.KEYWORD), Piece(" · "))


def decay_pieces(finding: KnownFinding) -> tuple[Piece, ...]:
    """Why a finding decayed, then whether what it cites is still in its place.

    The same in `status`, in `findings --decayed` and in `why`.
    """
    pairs = (
        (
            Piece(f"{one.reason}: ", Style.WARNING),
            Piece(without_source(one.unit), Style.PLACE),
        )
        for one in decay_reasons(finding)
    )
    pieces = joined(pairs)
    if finding.cited_in_place:
        return (*pieces, Piece(" · "), Piece("citations in place", Style.KEYWORD))
    return tuple(pieces)


def _reasons(finding: KnownFinding) -> Line:
    return (Piece(_BODY), *decay_pieces(finding))


def _places(finding: KnownFinding) -> list[str]:
    """Where each anchor is: its path, with its lines in the state.

    Lines that are not those of the state are not shown: the path alone.
    """
    if isinstance(finding.anchors, Withheld):
        return [f"↳ {path_of(unit) or unit}" for unit in finding.units]
    return [
        _place(anchor, place)
        for anchor, place in zip(finding.anchors, finding.places, strict=True)
    ]


def _place(anchor: Anchor, place: Place | None) -> str:
    if place is None:
        return f"↳ {path_of(anchor.unit) or anchor.unit}"
    return f"↳ {place.path}:{written_lines(place.lines)}"


def _anchors(finding: KnownFinding, places: list[str], column: int) -> list[Line]:
    if isinstance(finding.anchors, Withheld):
        texts = [WITHHELD] * len(places)
        notes: list[list[str]] = [[]] * len(places)
    else:
        texts = [shortened(first_line(anchor.text)) for anchor in finding.anchors]
        notes = [_notes(anchor) for anchor in finding.anchors]
    lines: list[Line] = []
    for place, text, noted in zip(places, texts, notes, strict=True):
        lines.append((Piece(_BODY + place.ljust(column), Style.PLACE), Piece(text)))
        if noted:
            # On a line of its own: in the place it moved the quoted text of every
            # anchor, by 39 columns for a reserved text; after the text, the corpus
            # could imitate it.
            said = " · ".join(noted)
            lines.append(
                (Piece(" " * (len(_BODY) + column) + f"({said})", Style.QUIET),)
            )
    return lines


def _notes(anchor: Anchor) -> list[str]:
    said = [NOTES[note] for note in anchor.notes]
    if anchor.control:
        said.append(control_said(anchor))
    return said


def control_said(anchor: Anchor) -> str:
    """Which lines decide whether the anchored text runs: `control lines 2, 4`."""
    numbers = ", ".join(str(one.line) for one in anchor.control)
    return f"control line{'s' if len(anchor.control) > 1 else ''} {numbers}"


def continued(text: str, indent: str) -> list[Line]:
    """A text on its lines, each indented: none of them starts at the first column."""
    return [(Piece(indent + line),) for line in text.split("\n")]
