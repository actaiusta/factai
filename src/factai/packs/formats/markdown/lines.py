"""The lines of a document as the library counts them, and where they are in it."""

import re

# The library makes the three ends alike before it counts the lines.
_LINE_END = re.compile(r"\r\n|\r|\n")
# What the library reads in place of a null character, one for one.
_NULL, _READ_AS = "\x00", "\ufffd"


class Lines:
    """The lines of a text, without their ends."""

    def __init__(self, text: str) -> None:
        self._text = text
        ends = list(_LINE_END.finditer(text))
        self._starts = [0, *(end.end() for end in ends)]
        self._ends = [*(end.start() for end in ends), len(text)]

    def __len__(self) -> int:
        return len(self._starts)

    def start(self, line: int) -> int:
        """Return where a line starts; the end of the text for a line after the last."""
        return self._starts[line] if line < len(self._starts) else len(self._text)

    def read(self, first: int, after_last: int) -> str:
        """Return some lines as the library reads them, joined by line feeds."""
        lines = (
            self._text[self._starts[line] : self._ends[line]]
            for line in range(first, after_last)
        )
        return "\n".join(lines).replace(_NULL, _READ_AS)

    def position(self, first: int, offset: int) -> int:
        """Return where a character is in the text, from its place in the lines read."""
        line = first
        while offset > self._ends[line] - self._starts[line]:
            offset -= self._ends[line] - self._starts[line] + 1
            line += 1
        return self._starts[line] + offset
