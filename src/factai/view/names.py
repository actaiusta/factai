"""How names and places are written in the console."""

import os
from collections.abc import Iterable, Mapping
from pathlib import Path

# As many characters as an abbreviation needs: a name shown can be written back.
_SHORTEST = 4


def shortest_names(names: Iterable[str]) -> Mapping[str, str]:
    """Return each name with the shortest start that no other name of its kind has."""
    kinds: dict[str, list[str]] = {}
    for name in names:
        kind, _, rest = name.partition("-")
        kinds.setdefault(kind, []).append(rest)
    shown = {}
    for kind, rests in kinds.items():
        ordered = sorted(set(rests))
        for index, rest in enumerate(ordered):
            neighbours = (
                ordered[max(index - 1, 0) : index] + ordered[index + 1 : index + 2]
            )
            shared = max(
                (_shared_start(rest, other) for other in neighbours), default=0
            )
            shown[f"{kind}-{rest}"] = f"{kind}-{rest[: max(_SHORTEST, shared + 1)]}"
    return shown


def claim_name(number: int, observation: str, observations: Mapping[str, str]) -> str:
    """Write a claim with the short name of its observation, then its number.

    The digits of a claim are the start of those of its observation: written so,
    the name is an abbreviation of the claim's.
    """
    return f"A-{observations[observation].removeprefix('O-')}.{number}"


def without_home(path: Path, home: Path) -> str:
    """Return a path, from `~` when it is inside the home folder."""
    if path == home:
        return "~"
    if path.is_relative_to(home):
        return os.path.join("~", path.relative_to(home))
    return str(path)


def _shared_start(one: str, other: str) -> int:
    return len(os.path.commonprefix([one, other]))
