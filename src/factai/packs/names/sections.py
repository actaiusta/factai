"""Names of sections: the anchor of each title, unique in its document, as in `usage`."""

import unicodedata
from collections.abc import Callable, Sequence

from ..api import Node
from .writing import RESERVED, Writer

_KEPT_AS_THEY_ARE = frozenset(f" -_{RESERVED}")
_LETTERS_AND_NUMBERS = ("L", "N")


def names(
    order: Sequence[tuple[Node, int | None]],
    writer: Writer,
    title_text: Callable[[str], str],
) -> list[str]:
    """Return the name of every section; the root, first in the order, has none."""
    anchors = [""] + [
        _anchor(title_text(writer.written(node.name.written if node.name else ())))
        for node, _ in order[1:]
    ]
    untitled = 0
    for position in range(1, len(order)):
        if not anchors[position]:
            untitled += 1
            anchors[position] = f"~{untitled}"
    result = list(anchors)
    alike: dict[str, list[int]] = {}
    for position in range(1, len(order)):
        alike.setdefault(anchors[position], []).append(position)
    for positions in alike.values():
        if len(positions) > 1:
            _tell_apart(positions, _paths(positions, order, anchors), result)
    return result


def _anchor(title: str) -> str:
    """Return a title as a link to it is written: lower case, hyphens for spaces."""
    kept = (
        character
        for character in title.lower()
        if character in _KEPT_AS_THEY_ARE
        or unicodedata.category(character).startswith(_LETTERS_AND_NUMBERS)
    )
    return "".join(kept).replace(" ", "-")


def _paths(
    positions: Sequence[int],
    order: Sequence[tuple[Node, int | None]],
    anchors: Sequence[str],
) -> dict[int, list[str]]:
    """Return, for each section, its anchor preceded by those of the sections around it."""
    paths = {}
    for position in positions:
        path = [anchors[position]]
        container = order[position][1]
        # The root is first in the order and has no anchor.
        while container:
            path.insert(0, anchors[container])
            container = order[container][1]
        paths[position] = path
    return paths


def _tell_apart(
    positions: Sequence[int], paths: dict[int, list[str]], result: list[str]
) -> None:
    """Name sections of the same title by the titles around them, as few as tell them apart."""
    pending = [list(positions)]
    taken = 2
    while pending:
        still_alike: dict[str, list[int]] = {}
        for group in pending:
            for position in group:
                name = ".".join(paths[position][-taken:])
                still_alike.setdefault(name, []).append(position)
        pending = []
        for name, group in still_alike.items():
            if len(group) > 1 and any(
                len(paths[position]) > taken for position in group
            ):
                pending.append(group)
                continue
            # Alike up to the root: numbered from the second, in the order of the text.
            for number, position in enumerate(group, 1):
                result[position] = name if number == 1 else f"{name}~{number}"
        taken += 1
