"""The Markdown format: the titles of a document divide it into sections."""

import sys

import markdown_it

from ...api import Format, Kind, Naming, Node
from . import sections, titles
from .headings import headings


def _parse(text: str) -> Node:
    return sections.tree(headings(text), len(text))


MARKDOWN = Format(
    name="markdown",
    version=1,
    subtypes={sections.ROOT: Kind.SECTION, sections.SECTION: Kind.SECTION},
    parse=_parse,
    extensions=frozenset({".md", ".markdown"}),
    # The names of the sections use the character tables of the interpreter;
    # the titles are found by the library.
    depends_on=(
        f"python{sys.version_info.major}.{sys.version_info.minor}",
        f"markdown-it-py{markdown_it.__version__}",
    ),
    naming=Naming.SECTIONS,
    title_text=titles.text_of,
)
