"""An anchor of a finding in the console, for `factai why`: its fields, then the text the
model saw there, with the lines of the document."""

from factai.corpus import without_source
from factai.knowledge import Withheld
from factai.view.report import AnchorReport
from factai.view.text import shortened, text_lines

from .finding_block import NOTES, WITHHELD, anchor_lines, control_said
from .lines import Line, Piece, Style, joined, labelled, numbered

# The fingerprints are shown by their start, as git shows a commit.
_SHOWN_DIGITS = 12


def anchor_lines_of(report: AnchorReport) -> tuple[Line, ...]:
    name = Piece(f"{report.finding}#{report.number}", Style.NAME)
    unit = Piece(without_source(report.unit), Style.PLACE)
    anchor = report.anchor
    if isinstance(anchor, Withheld):
        return (joined([(name,), (unit,), (Piece(WITHHELD, Style.QUIET),)]),)
    header = joined(
        [
            (name,),
            (unit,),
            (Piece(f"lines {anchor_lines(anchor)}"),),
            (Piece(f"state {anchor.state[:_SHOWN_DIGITS]}", Style.QUIET),),
            (Piece(f"reading R{anchor.reading}"),),
            (Piece(f"fp {anchor.reading_fingerprint[:_SHOWN_DIGITS]}", Style.QUIET),),
        ]
    )
    lines = [header, labelled("Quote", Piece(shortened(anchor.quote)))]
    if anchor.notes:
        lines.append(
            labelled("Notes", Piece(" · ".join(NOTES[note] for note in anchor.notes)))
        )
    text = text_lines(anchor.text)
    first = anchor.lines[0]
    numbers = [first + index for index in range(len(text))]
    if not anchor.control:
        lines.extend(numbered(numbers, text, None))
        return tuple(lines)
    lines.append(
        labelled(
            "Control", Piece(f"{control_said(anchor)}, marked ·: shown, not cited")
        )
    )
    shown = sorted(
        [(number, line, "   ") for number, line in zip(numbers, text, strict=True)]
        + [(one.line, one.text, " · ") for one in anchor.control],
        key=lambda one: one[0],
    )
    width = max(len(str(number)) for number, _, _ in shown)
    lines.extend(
        (Piece(f"  {number:>{width}}{marker}", Style.QUIET), Piece(line))
        for number, line, marker in shown
    )
    return tuple(lines)
