"""`factai show` in the console: a unit, then its text with the lines of the document."""

from factai.corpus import without_source
from factai.view.report import UnitReport
from factai.view.text import text_lines

from .lines import Line, Piece, Style, joined, numbered

# The fingerprints are shown by their start, as git shows a commit.
_SHOWN_DIGITS = 12
# The only representation of this version: the whole text of the unit.
REPRESENTATION = "full"


def unit_lines(report: UnitReport) -> tuple[Line, ...]:
    unit = report.unit
    parts: list[Line] = [
        (Piece(without_source(unit.key), Style.PLACE),),
        (Piece(f"{unit.kind.value}/{unit.subtype}"),),
        (Piece(REPRESENTATION, Style.KEYWORD),),
    ]
    if unit.lines is not None:
        parts.append((Piece(f"lines {_lines(unit.lines)}"),))
    if report.shown is None:
        parts.append(
            (Piece(report.outcome, Style.KEYWORD), Piece(f" ({report.reason})"))
        )
        return (joined(parts),)
    parts.append(
        (Piece(f"fp {report.shown.fingerprint[:_SHOWN_DIGITS]}", Style.QUIET),)
    )
    if report.tokens is not None:
        parts.append((Piece(f"{report.tokens:,} tokens"),))
    lines = text_lines(report.shown.text)
    lines[0] = report.indent + lines[0]
    first = unit.lines[0] if unit.lines is not None else 1
    # A placeholder at the start of the unit stands for line ends the text lacks.
    numbers = [first] + [
        first + index + report.shown.dropped_after_first
        for index in range(1, len(lines))
    ]
    return (joined(parts), *numbered(numbers, lines, report.most_lines))


def _lines(lines: tuple[int, int]) -> str:
    first, last = lines
    return str(first) if first == last else f"{first}-{last}"
