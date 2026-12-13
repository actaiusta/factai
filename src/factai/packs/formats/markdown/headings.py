"""The titles of a document, found by the library."""

from collections.abc import Iterator
from dataclasses import dataclass
from itertools import pairwise

from markdown_it import MarkdownIt

from ...api import Span
from . import front_matter
from .lines import Lines

# The text of the titles is read later, one title at a time: here only the blocks.
_BLOCKS = MarkdownIt("commonmark").enable("table").disable("inline")
_OPENS_A_TITLE = "heading_open"
_SIGN = "#"


@dataclass(frozen=True)
class Heading:
    """A title: its level, where its first line starts, where its text is written."""

    level: int
    start: int
    title: Span


def headings(text: str) -> Iterator[Heading]:
    """Yield the titles that start a section, in the order of the text."""
    lines = Lines(text)
    skipped = front_matter.lines_taken(lines)
    tokens = _BLOCKS.parse(text[lines.start(skipped) :])
    for opening, written in pairwise(tokens):
        # A title inside a quote or a list starts no section: it would end outside them.
        if opening.type != _OPENS_A_TITLE or opening.level or written.map is None:
            continue
        # The lines of the text of the title: not the line of signs under it, if any.
        first, after_last = (skipped + line for line in written.map)
        read = lines.read(first, after_last)
        # The text follows the signs; what the library trims around it is not in it.
        signs = (
            read.index(_SIGN) + len(opening.markup) if _SIGN in opening.markup else 0
        )
        found = read.index(written.content, signs)
        yield Heading(
            level=int(opening.tag[1:]),
            start=lines.start(first),
            title=Span(
                lines.position(first, found),
                lines.position(first, found + len(written.content)),
            ),
        )
