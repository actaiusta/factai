"""The text of a document with its reserved stretches hidden, and where its units fall in it."""

import re
from bisect import bisect_left, bisect_right
from collections.abc import Sequence
from dataclasses import dataclass

from factai.packs import Candidate, CandidateKind

_OPENING, _CLOSING = "‹", "›"
_LINE_END = "\n"


@dataclass(frozen=True)
class Reserved:
    """A stretch of a document that must not leave factai."""

    start: int
    end: int
    kind: CandidateKind
    # Its place among the reserved stretches of the document, from 1.
    number: int

    @property
    def placeholder(self) -> str:
        """What is written where the stretch was: the same wherever the stretch is shown."""
        return f"{_OPENING}reserved: {self.kind.label} #{self.number}{_CLOSING}"


def numbered(candidates: Sequence[Candidate]) -> tuple[Reserved, ...]:
    """Return the reserved stretches of a document, numbered in the order of its text."""
    return tuple(
        Reserved(candidate.start, candidate.end, candidate.kind, number)
        for number, candidate in enumerate(candidates, start=1)
    )


@dataclass(frozen=True)
class Stretch:
    """A stretch of a document in its hidden form."""

    text: str
    # Where it falls in the hidden form of the whole document.
    start: int
    end: int
    # Line ends that the hidden form of the document has after the first and after
    # the last placeholder of the stretch, and the stretch has not: those of the part
    # of a reserved stretch that lies outside it.
    dropped_after_first: int
    dropped_at_end: int
    # Which reserved stretches fall in it: the first, counted from 0, and how many.
    first_reserved: int
    reserved_count: int
    # True when every character of it is reserved: there is nothing to show.
    all_reserved: bool


class Obscurer:
    """Hides the reserved stretches of one document.

    Positions are counted in the hidden form: counted in the file, the position of
    what follows a secret would tell how long the secret is.
    """

    def __init__(self, text: str, reserved: Sequence[Reserved]) -> None:
        self._text = text
        self._reserved = reserved
        self._starts = [stretch.start for stretch in reserved]
        self._ends = [stretch.end for stretch in reserved]
        # For each reserved stretch, where its placeholder starts in the hidden form
        # and where what replaces it, line ends included, is over.
        self._written_from: list[int] = []
        self._written_to: list[int] = []
        moved = 0
        for stretch in reserved:
            lines = text.count(_LINE_END, stretch.start, stretch.end)
            self._written_from.append(stretch.start + moved)
            moved += len(stretch.placeholder) + lines - (stretch.end - stretch.start)
            self._written_to.append(stretch.end + moved)
        self.document = self.of(0, len(text)).text

    def of(self, start: int, end: int) -> Stretch:
        """Return the hidden form of a stretch of the document.

        A reserved stretch that goes past an end of it is replaced, for the part
        inside, by its whole placeholder and the line ends of that part: every line
        keeps the number it has in the file.
        """
        text = self._text
        first = bisect_right(self._ends, start)
        after = bisect_left(self._starts, end)
        if start == end:
            after = first
        pieces: list[str] = []
        position = start
        for index in range(first, after):
            stretch = self._reserved[index]
            inside_from = max(start, stretch.start)
            inside_to = min(end, stretch.end)
            pieces.append(text[position:inside_from])
            pieces.append(stretch.placeholder)
            pieces.append(_LINE_END * text.count(_LINE_END, inside_from, inside_to))
            position = inside_to
        pieces.append(text[position:end])
        shown = sum(map(len, pieces[::3]))
        cut_at_start = first < after and self._starts[first] < start
        cut_at_end = first < after and self._ends[after - 1] > end
        return Stretch(
            text="".join(pieces),
            start=self._written_from[first] if cut_at_start else self._moved(start),
            end=self._written_to[after - 1] if cut_at_end else self._moved(end),
            dropped_after_first=(
                text.count(_LINE_END, self._starts[first], start) if cut_at_start else 0
            ),
            dropped_at_end=(
                text.count(_LINE_END, end, self._ends[after - 1]) if cut_at_end else 0
            ),
            first_reserved=first,
            reserved_count=after - first,
            # A stretch with no characters hides nothing.
            all_reserved=after > first and not shown,
        )

    def _moved(self, position: int) -> int:
        """Return where a position outside every reserved stretch falls in the hidden form."""
        before = bisect_right(self._ends, position)
        if before < len(self._starts) and self._starts[before] < position:
            # Inside a reserved stretch: an empty stretch there starts at the placeholder.
            return self._written_from[before]
        if before == 0:
            return position
        return position + self._written_to[before - 1] - self._ends[before - 1]


def stretch_text(
    document: str, start: int, end: int, dropped_after_first: int, dropped_at_end: int
) -> str:
    """Return the hidden form of a stretch from the hidden form of its document."""
    text = (
        document[start : end - dropped_at_end]
        if dropped_at_end
        else document[start:end]
    )
    if dropped_after_first:
        # The stretch starts inside a reserved one: its text starts with the placeholder.
        closing = text.index(_CLOSING) + 1
        text = text[:closing] + text[closing + dropped_after_first :]
    return text


def offset_in_stretch(text: str, dropped_after_first: int, offset: int) -> int:
    """Return how far from the start of its stretch, in the document, a character of a text is."""
    if not dropped_after_first or offset < text.index(_CLOSING) + 1:
        return offset
    return offset + dropped_after_first


def offset_in_text(text: str, dropped_after_first: int, offset: int) -> int:
    """Return where in a text is a character that is this far from the start of its stretch.

    The character is none of the line ends the text lacks.
    """
    if not dropped_after_first or offset < text.index(_CLOSING) + 1:
        return offset
    return offset - dropped_after_first


_PLACEHOLDER = re.compile(
    f"{_OPENING}reserved: [^{_OPENING}{_CLOSING}\n]+ #[0-9]+{_CLOSING}"
)


def placeholders_in(text: str) -> tuple[tuple[int, int], ...]:
    """Return where a text has what reads as a placeholder, whoever wrote it."""
    return tuple(found.span() for found in _PLACEHOLDER.finditer(text))


_NAMED = re.compile(f"{_OPENING}reserved: (.+) #[0-9]+{_CLOSING}")
_KINDS = {kind.label: kind for kind in CandidateKind}


def kind_named(placeholder: str) -> CandidateKind:
    """Return the kind a placeholder written by factai names; raise ValueError otherwise."""
    found = _NAMED.fullmatch(placeholder)
    kind = None if found is None else _KINDS.get(found.group(1))
    if kind is None:
        raise ValueError("the placeholder names no kind of reserved text")
    return kind


class Lines:
    """The lines of a text: the line of a character is 1 plus the line ends before it."""

    def __init__(self, text: str) -> None:
        self._ends = [found.start() for found in re.finditer(_LINE_END, text)]

    def of(self, start: int, end: int) -> tuple[int, int]:
        """Return the lines of the first and of the last character of a stretch."""
        first = bisect_left(self._ends, start) + 1
        last = bisect_left(self._ends, end - 1) + 1 if end > start else first
        return first, last
