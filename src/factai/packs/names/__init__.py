"""The names of the units of a document, by the rules common to every format.

A name is built here from the stretches a format points at, with the reserved text
known: what is reserved is written as one ellipsis, so no name carries a secret.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from ..api import Format, Interval, Naming, Node, Span
from . import members, sections
from .writing import RESERVED, Writer

__all__ = ["RESERVED", "Unit", "named_units"]


@dataclass(frozen=True)
class Unit:
    """A unit of a document with its name."""

    # None for the root: the document names it.
    name: str | None
    subtype: str
    span: Span
    # Where its container is in the sequence of the units; None for the root.
    container: int | None


def named_units(
    root: Node, text: str, reserved: Sequence[Interval], made_by: Format
) -> tuple[Unit, ...]:
    """Return the units of a tree in the order of the text, each with its name.

    ``reserved`` are the reserved stretches of the text, in its order and without overlaps.
    """
    order = _in_the_order_of_the_text(root)
    writer = Writer(text, reserved)
    if made_by.naming is Naming.SECTIONS:
        names = sections.names(order, writer, made_by.title_text)
    else:
        names = members.names(order, writer)
    return tuple(
        Unit(name or None, node.subtype, node.span, container)
        for name, (node, container) in zip(names, order, strict=True)
    )


def _in_the_order_of_the_text(root: Node) -> list[tuple[Node, int | None]]:
    """Return every node with where its container is in the same list."""
    order: list[tuple[Node, int | None]] = []
    pending: list[tuple[Node, int | None]] = [(root, None)]
    while pending:
        node, container = pending.pop()
        position = len(order)
        order.append((node, container))
        pending.extend((child, position) for child in reversed(node.children))
    return order
