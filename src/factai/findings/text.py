"""The comparison of texts: spaces and line ends count as one space, and nothing else is changed."""

import re
import unicodedata
from bisect import bisect_left
from collections.abc import Iterator

# Space, tab, line end, carriage return, form feed and vertical tab.
_SPACES = re.compile(r"[ \t\n\r\f\v]+")


def normalised_quote(quote: str) -> str:
    """Return a citation as it is compared: spaces reduced, none at its ends."""
    return _SPACES.sub(" ", quote).strip(" ")


def normalised_statement(statement: str) -> str:
    """Return a statement as it enters the identity of a finding."""
    return normalised_quote(unicodedata.normalize("NFC", statement))


class Normalised:
    """A text as it is compared, with the way back from each of its characters."""

    def __init__(self, text: str) -> None:
        self.text = _SPACES.sub(" ", text)
        # For each run of spaces longer than one character: where its one space is in
        # the compared text, and how many characters all the runs up to it took away.
        self._at: list[int] = []
        self._taken: list[int] = []
        # Where those runs start and end in the text as it was.
        self._starts: list[int] = []
        self._ends: list[int] = []
        taken = 0
        for run in _SPACES.finditer(text):
            if run.end() - run.start() > 1:
                self._at.append(run.start() - taken)
                taken += run.end() - run.start() - 1
                self._taken.append(taken)
                self._starts.append(run.start())
                self._ends.append(run.end())

    def origin(self, index: int) -> int:
        """Return where a character of the compared text is in the text as it was."""
        runs_before = bisect_left(self._at, index)
        return index + (self._taken[runs_before - 1] if runs_before else 0)

    def index_from(self, origin: int) -> int:
        """Return the first character of the compared text that is at a place or after it."""
        runs_before = bisect_left(self._starts, origin)
        if runs_before and origin < self._ends[runs_before - 1]:
            # Inside a run: its one space is before the place, what follows is after.
            return self._at[runs_before - 1] + 1
        return origin - (self._taken[runs_before - 1] if runs_before else 0)

    def place(self, at: int, length: int) -> tuple[int, int]:
        """Return where a stretch of the compared text is in the text as it was."""
        return self.origin(at), self.origin(at + length - 1) + 1

    def occurrences(self, quote: str) -> Iterator[tuple[int, int]]:
        """Yield each place the text holds a compared citation, overlapping ones too.

        A place goes from the first to the last character of the citation, in the
        text as it was; the citation neither starts nor ends with a space.
        """
        at = self.text.find(quote)
        while at >= 0:
            yield self.place(at, len(quote))
            at = self.text.find(quote, at + 1)
