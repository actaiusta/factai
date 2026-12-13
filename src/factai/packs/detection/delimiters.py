"""Lines that imitate the lines factai writes to open and close the parts of a prompt."""

import re
from collections.abc import Iterator

from .characters import to_plain_line
from .expressions import Span, expression

_TO_PLAIN_LINE = to_plain_line()
# Searched anywhere in the rewritten line: an imitation may follow other words.
_DELIMITER = expression(
    r"={3}[ \t]*(?:END[ \t]+R[0-9]+\b|R[0-9]+\b|QUESTION\b|STARTING POINTS\b|END INPUT\b)",
    re.IGNORECASE,
)


def imitates_prompt_delimiter(text: str) -> bool:
    """Tell whether a line of the text would read as a delimiter of the prompt."""
    return _DELIMITER.search(text.translate(_TO_PLAIN_LINE)) is not None


def find(text: str) -> Iterator[Span]:
    """Yield each line that imitates a delimiter, whole and without its line end."""
    plain = text.translate(_TO_PLAIN_LINE)
    if _DELIMITER.search(plain) is None:
        return
    start = 0
    for line, plain_line in zip(text.split("\n"), plain.split("\n"), strict=True):
        if _DELIMITER.search(plain_line) is not None:
            yield start, start + len(line.removesuffix("\r"))
        start += len(line) + 1
