"""The text of a title: what a reader sees of it, without the signs of its markup."""

from collections.abc import MutableMapping
from typing import Any

from markdown_it import MarkdownIt

_INLINE = MarkdownIt("commonmark")
_TEXT = frozenset({"text", "code_inline"})
_LINE_BREAK = frozenset({"softbreak", "hardbreak"})


class _EveryLabel:
    """The labels of the links of a document, as if every one were defined.

    A title is read alone, away from the lines that define the labels: a link
    that names a label is read as a link, as it is where the label is defined.
    """

    def get(self, label: str, default: object = None) -> dict[str, str]:
        return {"href": "", "title": ""}


def text_of(title: str) -> str:
    """Return plain text and inline code of a title, with a space for each line break."""
    environment: MutableMapping[str, Any] = {"references": _EveryLabel()}
    parts = []
    for inline in _INLINE.parseInline(title, environment):
        for token in inline.children or ():
            if token.type in _TEXT:
                parts.append(token.content)
            elif token.type in _LINE_BREAK:
                parts.append(" ")
    return "".join(parts)
