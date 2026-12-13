"""The shown text: the readings the model received, and where a citation is found in them."""

from collections.abc import Sequence
from dataclasses import dataclass

from factai.corpus import offset_in_stretch, placeholders_in

from .text import Normalised


@dataclass(frozen=True)
class ShownReading:
    """A reading as the model received it."""

    number: int
    key: str
    document: str
    # Where its unit starts in the text of the document with its reserved text hidden.
    start: int
    # Line ends the document has after the first placeholder and the text has not.
    dropped_after_first: int
    first_line: int
    fingerprint: str
    text: str


@dataclass(frozen=True)
class Place:
    """A stretch of a document: the same place whichever reading shows it."""

    document: str
    start: int
    end: int


@dataclass(frozen=True)
class Seen:
    """A citation found in a reading: the stretch of the text of the reading."""

    reading: ShownReading
    start: int
    end: int

    @property
    def text(self) -> str:
        return self.reading.text[self.start : self.end]

    @property
    def lines(self) -> tuple[int, int]:
        """The lines of the first and of the last character, the same as in the file."""
        text, first = self.reading.text, self.reading.first_line
        return (
            first + text.count("\n", 0, self.start),
            first + text.count("\n", 0, self.end - 1),
        )


class Shown:
    """The readings of one observation."""

    def __init__(self, readings: Sequence[ShownReading]) -> None:
        self._readings = sorted(readings, key=lambda reading: reading.number)
        self._compared = [Normalised(reading.text) for reading in self._readings]
        self._placeholders = {
            reading.number: placeholders_in(reading.text) for reading in self._readings
        }
        self.by_number = {reading.number: reading for reading in self._readings}

    def places(self, quote: str) -> dict[Place, list[Seen]]:
        """Return each place a compared citation is found at, with the readings that show it.

        Two readings that show the same text of the same document give one place.
        """
        found: dict[Place, list[Seen]] = {}
        for reading, compared in zip(self._readings, self._compared, strict=True):
            for start, end in compared.occurrences(quote):
                place = Place(
                    reading.document,
                    reading.start + _in_document(reading, start),
                    reading.start + _in_document(reading, end - 1) + 1,
                )
                found.setdefault(place, []).append(Seen(reading, start, end))
        return found

    def holds_placeholder(self, seen: Seen) -> bool:
        """Tell whether a stretch of a reading has, whole or in part, a placeholder."""
        return any(
            start < seen.end and seen.start < end
            for start, end in self._placeholders[seen.reading.number]
        )


def _in_document(reading: ShownReading, offset: int) -> int:
    return offset_in_stretch(reading.text, reading.dropped_after_first, offset)
