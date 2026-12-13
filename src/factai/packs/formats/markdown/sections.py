"""The tree of a document: every title starts a section, inside the one of a title above it."""

from collections.abc import Iterable
from dataclasses import dataclass, field

from ...api import Name, Node, Span
from .headings import Heading

ROOT = "markdown"
SECTION = "heading"


@dataclass
class _Open:
    """A section whose end is not known yet."""

    heading: Heading
    inside: list[Node] = field(default_factory=list)


def tree(found: Iterable[Heading], length: int) -> Node:
    """Return the root of the sections the titles of a text start."""
    top: list[Node] = []
    still_open: list[_Open] = []

    def close(end: int) -> None:
        section = still_open.pop()
        heading = section.heading
        around = still_open[-1].inside if still_open else top
        around.append(
            Node(
                SECTION,
                Span(heading.start, end),
                Name((heading.title,)),
                tuple(section.inside),
            )
        )

    for heading in found:
        # A section ends at the next title of its level or of one above.
        while still_open and still_open[-1].heading.level >= heading.level:
            close(heading.start)
        still_open.append(_Open(heading))
    while still_open:
        close(length)
    return Node(ROOT, Span(0, length), children=tuple(top))
