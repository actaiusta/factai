"""Observations replayed from their replies: the archive is read, the state is not indexed."""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from factai import knowledge
from factai.interfaces import Surroundings
from factai.interfaces.operations import NamesAmbiguous, NoSuchName
from factai.store import Archive

from ..common import open_recorded


class NotForReplay(Exception):
    """What was written names no observation."""


@dataclass(frozen=True)
class Replays:
    # Each observation by its whole name, in the order replayed, with what it gave.
    replayed: tuple[tuple[str, knowledge.Replayed | knowledge.ReadDifferently], ...]
    # Every observation of the archive: a name is shortened among all of them.
    names: tuple[str, ...]


def replay_observations(
    surroundings: Surroundings, folder: Path, written: Sequence[str], *, every: bool
) -> Replays:
    """Replay the observations named, or every one, in the order named or made.

    Raises ArchiveMissing without making an archive, NotForReplay, NoSuchName and
    NamesAmbiguous.
    """
    with open_recorded(surroundings, folder) as archive:
        names = knowledge.observation_names(archive)
        chosen = names if every else _named(archive, written)
        replayed = []
        for name in chosen:
            one = knowledge.replay(archive, name)
            if one is None:
                raise NoSuchName
            replayed.append((name, one))
    return Replays(tuple(replayed), names)


def _named(archive: Archive, written: Sequence[str]) -> tuple[str, ...]:
    """Resolve each name written once, in the order first written."""
    chosen: dict[str, None] = {}
    for one in written:
        try:
            named = knowledge.named(one)
        except knowledge.NotAName:
            raise NotForReplay from None
        if named.kind is not knowledge.Kind.OBSERVATION:
            raise NotForReplay
        found = knowledge.resolve(archive, named)
        if isinstance(found, knowledge.Unknown):
            raise NoSuchName
        if isinstance(found, knowledge.Ambiguous):
            raise NamesAmbiguous(found.candidates, found.more)
        chosen[found.name] = None
    return tuple(chosen)
