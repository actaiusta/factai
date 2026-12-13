"""What holds of the tree of every document, whatever its format."""

from collections.abc import Iterator
from enum import Enum
from itertools import pairwise

from .api import Format, Node, Span


class TreeFault(Enum):
    """Which rule a tree breaks."""

    ROOT_IS_NOT_THE_WHOLE_TEXT = "root_is_not_the_whole_text"
    UNKNOWN_SUBTYPE = "unknown_subtype"
    UNIT_WITHOUT_A_NAME = "unit_without_a_name"
    OUTSIDE_ITS_CONTAINER = "outside_its_container"
    UNITS_OVERLAP = "units_overlap"
    NAME_OUTSIDE_THE_TEXT = "name_outside_the_text"


class InvalidTree(Exception):
    """A format returned a tree that breaks a rule: a defect of the format."""

    def __init__(self, fault: TreeFault) -> None:
        super().__init__(fault)
        self.fault = fault


def verify(root: Node, text_length: int, made_by: Format) -> None:
    """Raise InvalidTree unless the tree divides a text of this length as a tree must."""
    if root.span != Span(0, text_length) or root.name is not None:
        raise InvalidTree(TreeFault.ROOT_IS_NOT_THE_WHOLE_TEXT)
    for node, container in walk(root):
        if node.subtype not in made_by.subtypes:
            raise InvalidTree(TreeFault.UNKNOWN_SUBTYPE)
        if container is not None:
            _verify_inner(node, container, text_length)
        _verify_children(node)


def walk(root: Node) -> Iterator[tuple[Node, Node | None]]:
    """Yield every node with its container, in the order of the text."""
    pending: list[tuple[Node, Node | None]] = [(root, None)]
    while pending:
        node, container = pending.pop()
        yield node, container
        pending.extend((child, node) for child in reversed(node.children))


def _verify_inner(node: Node, container: Node, text_length: int) -> None:
    if node.name is None:
        raise InvalidTree(TreeFault.UNIT_WITHOUT_A_NAME)
    inside = (
        container.span.start <= node.span.start <= node.span.end <= container.span.end
    )
    if not inside:
        raise InvalidTree(TreeFault.OUTSIDE_ITS_CONTAINER)
    for piece in (*node.name.written, *node.name.label):
        if isinstance(piece, Span) and not 0 <= piece.start <= piece.end <= text_length:
            raise InvalidTree(TreeFault.NAME_OUTSIDE_THE_TEXT)


def _verify_children(node: Node) -> None:
    for before, after in pairwise(node.children):
        if after.span.start < before.span.end:
            raise InvalidTree(TreeFault.UNITS_OVERLAP)
