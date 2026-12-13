"""The text of a name, with one ellipsis where the document holds reserved text."""

import re
from bisect import bisect_right
from collections.abc import Sequence

from ..api import Interval, Piece, Span
from ..detection import imitates_prompt_delimiter
from ..detection.characters import LISTED_SPACES

RESERVED = "…"

_SPACES = re.compile(f"[{re.escape(LISTED_SPACES)}]+")
# The separators of lines and of paragraphs, U+2028 and U+2029.
_SEPARATORS = "".join(map(chr, (0x2028, 0x2029)))
_CONTROL = re.compile(rf"[\x00-\x1f\x7f-\x9f{_SEPARATORS}]")
# A name is written between the dots of a key as it is, unless it holds one of these.
_NOT_IN_A_PLAIN_NAME = re.compile(f'[.\\[\\]"~{re.escape(LISTED_SPACES)}]')


class Writer:
    """Writes the pieces of the names of one document."""

    def __init__(self, text: str, reserved: Sequence[Interval]) -> None:
        self._text = text
        self._reserved = reserved
        self._ends = [stretch.end for stretch in reserved]

    def written(self, pieces: Sequence[Piece]) -> str:
        """Return the text of the pieces: words of the format, and what the document shows."""
        return "".join(
            piece if isinstance(piece, str) else self._shown(piece) for piece in pieces
        )

    def name(self, pieces: Sequence[Piece]) -> str:
        """Return a name as it is written between the dots of a key."""
        text = _harmless(self.written(pieces))
        if _NOT_IN_A_PLAIN_NAME.search(text) is None:
            return text
        quoted = text.replace("\\", "\\\\").replace('"', '\\"')
        return f'["{quoted}"]'

    def label(self, pieces: Sequence[Piece]) -> str:
        """Return a label as it is written between the brackets of a name, on one line."""
        text = _harmless(_SPACES.sub(" ", self.written(pieces)))
        return text.replace("\\", "\\\\").replace("]", "\\]")

    def _shown(self, span: Span) -> str:
        parts = []
        position = span.start
        index = bisect_right(self._ends, span.start)
        while index < len(self._reserved) and self._reserved[index].start < span.end:
            stretch = self._reserved[index]
            parts.append(self._text[position : max(position, stretch.start)])
            parts.append(RESERVED)
            position = min(span.end, stretch.end)
            index += 1
        parts.append(self._text[position : span.end])
        return "".join(parts)


def _harmless(text: str) -> str:
    # A key is written in lines of the prompt: a line end would add a line to it,
    # an imitation would put a delimiter in one.
    if _CONTROL.search(text) is not None or imitates_prompt_delimiter(text):
        return RESERVED
    return text
