"""What a replay changed in the elements of a reply, field by field.

Computed on the elements in their recorded form, an element by its place in the reply.
"""

from collections.abc import Iterator, Mapping
from dataclasses import dataclass

from factai.corpus import canonical_text


class _Absent:
    """The side of a change where the value is not there at all."""

    def __repr__(self) -> str:
        return "ABSENT"


ABSENT = _Absent()


@dataclass(frozen=True)
class Change:
    element: int
    # Where in the element, as a JSON pointer: "" is the whole element.
    path: str
    recorded: object
    replayed: object


def changes(
    recorded: Mapping[int, object], replayed: Mapping[int, object]
) -> tuple[Change, ...]:
    """Every field that differs, by place and then in the order of the recorded form."""
    return tuple(
        Change(number, path, before, after)
        for number in sorted(recorded.keys() | replayed.keys())
        for path, before, after in _differences(
            recorded.get(number, ABSENT), replayed.get(number, ABSENT), ""
        )
    )


def _differences(
    before: object, after: object, path: str
) -> Iterator[tuple[str, object, object]]:
    if isinstance(before, Mapping) and isinstance(after, Mapping):
        for key in [*before, *(key for key in after if key not in before)]:
            yield from _differences(
                before.get(key, ABSENT),
                after.get(key, ABSENT),
                f"{path}/{_escaped(key)}",
            )
    elif isinstance(before, list) and isinstance(after, list):
        for index in range(max(len(before), len(after))):
            yield from _differences(
                before[index] if index < len(before) else ABSENT,
                after[index] if index < len(after) else ABSENT,
                f"{path}/{index}",
            )
    elif _written(before) != _written(after):
        yield path, before, after


def _written(value: object) -> str | None:
    # As the replay compares: in the canonical serialization, byte for byte.
    return None if value is ABSENT else canonical_text(value)


def _escaped(key: object) -> str:
    return str(key).replace("~", "~0").replace("/", "~1")
