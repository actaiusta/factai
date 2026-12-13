"""`factai map` in the console: the container, then its rows as a tree under named columns."""

from collections.abc import Sequence

from factai.corpus import without_source
from factai.view.report import MapReport, MapRow

from .lines import Line, Piece, Style, joined

_GAP = "  "
_HEADINGS = ("", "type", "lines", "tokens", "inside")
# The size is aligned on the right, the other columns on the left.
_SIZE = 3
# Before a row, one of these for each level above it, then the branch of the row: a
# vertical line goes on while the row of that level has siblings below it.
_GOES_ON, _ENDED = "│  ", "   "
_BRANCH, _LAST_BRANCH = "├─ ", "└─ "


def map_lines(report: MapReport) -> tuple[Line, ...]:
    container = _container(report.container)
    if not report.rows:
        return (container,)
    headings = tuple((Piece(one, Style.LABEL),) if one else () for one in _HEADINGS)
    cells = [
        _cells(row, branch)
        for row, branch in zip(report.rows, _branches(report.rows), strict=True)
    ]
    widths = [
        max(_width(one[column]) for one in (headings, *cells))
        for column in range(len(_HEADINGS))
    ]
    return (
        container,
        (),
        _row(headings, widths),
        *(_row(one, widths) for one in cells),
    )


def _container(row: MapRow) -> Line:
    name = row.written if row.folder else without_source(row.key)
    kind = (Piece(f"{row.kind}/{row.subtype}"),)
    where = (Piece(_lines(row.lines, "lines ")),) if row.lines is not None else ()
    if row.tokens is not None and row.outcome == "shown":
        size: Line = (Piece(f"{row.tokens:,} tokens"),)
    else:
        size = _size(row)
    contents = _counts(row, "inside")
    parts: list[Line] = [(Piece(name, Style.PLACE),), kind, where, size]
    if contents:
        parts.append((Piece(" · ".join(contents)),))
    return joined([part for part in parts if part])


def _branches(rows: Sequence[MapRow]) -> list[str]:
    """The guide before each row: rows come in the order of the tree, depth first."""
    levels = [row.level for row in rows]
    has_sibling_below = [_sibling_below(levels, index) for index in range(len(levels))]
    branches = []
    # For each level, whether the row last met at that level has a sibling below.
    open_levels: dict[int, bool] = {}
    for index, level in enumerate(levels):
        above = "".join(
            _GOES_ON if open_levels.get(one) else _ENDED for one in range(1, level)
        )
        last = not has_sibling_below[index]
        branches.append(above + (_LAST_BRANCH if last else _BRANCH))
        open_levels[level] = not last
    return branches


def _sibling_below(levels: list[int], index: int) -> bool:
    for level in levels[index + 1 :]:
        if level <= levels[index]:
            return level == levels[index]
    return False


def _cells(row: MapRow, branch: str) -> tuple[Line, ...]:
    name = (Piece(branch, Style.QUIET), Piece(row.written, Style.PLACE))
    kind = (Piece(row.subtype),)
    where = (Piece(_lines(row.lines, "")),) if row.lines is not None else ()
    contents = _counts(row, "")
    inside = (Piece(" · ".join(contents)),) if contents else ()
    return name, kind, where, _size(row), inside


def _size(row: MapRow) -> Line:
    if row.outcome in ("excluded", "unavailable"):
        return (
            Piece(row.outcome or "", Style.KEYWORD),
            Piece(f" ({row.reason})"),
        )
    if row.tokens is not None:
        return (Piece(f"{row.tokens:,}"),)
    return ()


def _row(cells: tuple[Line, ...], widths: list[int]) -> Line:
    pieces: list[Piece] = []
    for column, cell in enumerate(cells):
        padding = Piece(" " * (widths[column] - _width(cell)))
        if column:
            pieces.append(Piece(_GAP))
        pieces.extend((padding, *cell) if column == _SIZE else (*cell, padding))
    while pieces and not pieces[-1].text.strip():
        pieces.pop()
    return tuple(pieces)


def _counts(row: MapRow, inside: str) -> list[str]:
    """What a row holds; the units inside are counted with a word only in the container."""
    if row.folder:
        counted = ((row.documents, "document"), (row.folders, "folder"))
        return [_counted(number, word) for number, word in counted if number]
    parts = []
    if row.inside:
        parts.append(f"{row.inside} {inside}".rstrip())
    if row.values:
        parts.append(_counted(row.values, "value"))
    return parts


def _counted(number: int, word: str) -> str:
    return f"{number} {word}" if number == 1 else f"{number} {word}s"


def _lines(lines: tuple[int, int], before: str) -> str:
    first, last = lines
    return f"{before}{first}" if first == last else f"{before}{first}-{last}"


def _width(cell: Line) -> int:
    return sum(len(piece.text) for piece in cell)
