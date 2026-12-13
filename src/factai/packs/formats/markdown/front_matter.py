"""The front matter: lines of data some tools put before the text of a document."""

from .lines import Lines

_OPENS = "---"
_CLOSES = frozenset({"---", "..."})
_AFTER_THE_SIGNS = " \t"


def lines_taken(lines: Lines) -> int:
    """Return how many lines the front matter takes; none when the document has none."""
    if lines.read(0, 1).rstrip(_AFTER_THE_SIGNS) != _OPENS:
        return 0
    for line in range(1, len(lines)):
        if lines.read(line, line + 1).rstrip(_AFTER_THE_SIGNS) in _CLOSES:
            return line + 1
    # Never closed: the first line is a rule drawn across the page.
    return 0
