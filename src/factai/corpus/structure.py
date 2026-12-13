"""The tree of the units of a document, as it is kept: where each unit is, without its name."""

import json
from dataclasses import dataclass
from typing import Any

from factai.packs import FORMATS, TEXT, Format, Name, Node, Piece, Span

from .canonical import canonical_text
from .model import FormatReason

FORMATS_BY_NAME: dict[str, Format] = {one.name: one for one in (*FORMATS, TEXT)}

_Written = list[object]


@dataclass(frozen=True)
class Structure:
    """The tree of a document, with the format that made it."""

    # `text`, with a reason, when the format of the name could not read the document.
    format: str
    reason: FormatReason | None
    root: Node


def as_plain_text(length: int, reason: FormatReason | None = None) -> Structure:
    """Return the tree of a document no format divides: the root alone."""
    root = Node(next(iter(TEXT.subtypes)), Span(0, length))
    return Structure(TEXT.name, reason, root)


def to_text(structure: Structure) -> str:
    """Write a tree as the text that is kept; the same tree gives the same text."""
    reason = None if structure.reason is None else structure.reason.value
    return canonical_text(
        {
            "format": structure.format,
            "reason": reason,
            "tree": _written(structure.root),
        }
    )


def from_text(text: str) -> Structure:
    """Read back a tree written by `to_text`."""
    kept = json.loads(text)
    reason = None if kept["reason"] is None else FormatReason(kept["reason"])
    return Structure(kept["format"], reason, _node(kept["tree"]))


def _written(node: Node) -> _Written:
    name = None
    if node.name is not None:
        name = [_pieces(node.name.written), _pieces(node.name.label)]
    children = [_written(child) for child in node.children]
    return [node.subtype, node.span.start, node.span.end, name, children]


def _pieces(pieces: tuple[Piece, ...]) -> _Written:
    return [
        piece if isinstance(piece, str) else [piece.start, piece.end]
        for piece in pieces
    ]


def _node(written: Any) -> Node:
    subtype, start, end, name, children = written
    return Node(
        subtype=subtype,
        span=Span(start, end),
        name=None if name is None else Name(_read(name[0]), _read(name[1])),
        children=tuple(_node(child) for child in children),
    )


def _read(pieces: Any) -> tuple[Piece, ...]:
    return tuple(
        piece if isinstance(piece, str) else Span(piece[0], piece[1])
        for piece in pieces
    )
