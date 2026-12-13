"""Names of members: what each unit is called in its container, as in `Session.send`."""

from collections import Counter
from collections.abc import Sequence

from ..api import Node
from .writing import Writer


def names(order: Sequence[tuple[Node, int | None]], writer: Writer) -> list[str]:
    """Return the name of every unit: the one of its container, a dot, and its own."""
    result = [""] * len(order)
    contained: dict[int, list[int]] = {}
    for position, (_, container) in enumerate(order):
        if container is not None:
            contained.setdefault(container, []).append(position)
    # A container comes before what it contains, so its name is ready when needed.
    for container, positions in sorted(contained.items()):
        prefix = f"{result[container]}." if result[container] else ""
        segments = _segments([order[position][0] for position in positions], writer)
        for position, segment in zip(positions, segments, strict=True):
            result[position] = prefix + segment
    return result


def _segments(siblings: Sequence[Node], writer: Writer) -> list[str]:
    """Return what each unit of a container is called in it, no two alike."""
    names = [node.name for node in siblings]
    written = [writer.name(name.written) if name else "" for name in names]
    repeated = {one for one, times in Counter(written).items() if times > 1}
    seen: Counter[str] = Counter()
    segments = []
    for name, segment in zip(names, written, strict=True):
        # A label enters the name only where it is needed: it tells alternatives apart.
        if segment and segment in repeated and name is not None and name.label:
            segment = f"{segment}[{writer.label(name.label)}]"
        seen[segment] += 1
        if not segment:
            segments.append(f"~{seen[segment]}")
        else:
            segments.append(
                segment if seen[segment] == 1 else f"{segment}~{seen[segment]}"
            )
    return segments
