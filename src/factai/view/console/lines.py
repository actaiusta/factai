"""Lines for the console: pieces of text, each with the role that gives its colour."""

from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum

from factai.view.terminal import for_terminal
from factai.view.text import ELLIPSIS

# Labels end at this column: "Knowledge" and "Unreadable" are the longest.
LABEL_WIDTH = 11


class Style(Enum):
    """What a piece is: the console gives each its colour, a file or a pipe none."""

    LABEL = "label"
    NAME = "name"
    PLACE = "place"
    # A word of factai's vocabulary: a pertinence, a need, an outcome.
    KEYWORD = "keyword"
    WARNING = "warning"
    PROBLEM = "problem"
    QUIET = "quiet"


@dataclass(frozen=True)
class Piece:
    """A stretch of a line. Its text is made fit for a terminal as the piece is made."""

    text: str
    style: Style | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "text", for_terminal(self.text))


Line = tuple[Piece, ...]


def labelled(label: str, *pieces: Piece) -> Line:
    return (Piece(f"{label:<{LABEL_WIDTH}}", Style.LABEL), *pieces)


def indented(*pieces: Piece) -> Line:
    return (Piece(" " * LABEL_WIDTH), *pieces)


def joined(parts: Iterable[Line], separator: str = " · ") -> Line:
    """Return the parts on one line, with a separator between two."""
    pieces: list[Piece] = []
    for part in parts:
        if pieces:
            pieces.append(Piece(separator))
        pieces.extend(part)
    return tuple(pieces)


def plain(lines: Iterable[Line]) -> str:
    """Return the lines as text without colours, each ended by a line break."""
    return "".join("".join(piece.text for piece in line) + "\n" for line in lines)


def numbered(numbers: list[int], lines: list[str], most: int | None) -> list[Line]:
    """Each line of a text after its number in the document, then an ellipsis if cut."""
    shown = lines if most is None else lines[:most]
    width = max((len(str(number)) for number in numbers[: len(shown)]), default=1)
    written: list[Line] = [
        (Piece(f"  {number:>{width}}", Style.QUIET), Piece(f"  {line}" if line else ""))
        for number, line in zip(numbers, shown, strict=False)
    ]
    if len(shown) < len(lines):
        written.append((Piece(f"  {ELLIPSIS}"),))
    return written
