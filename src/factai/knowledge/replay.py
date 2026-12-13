"""An observation replayed from its replies: its anchoring worked out again from the archive."""

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

from factai import findings, reading
from factai.corpus import (
    StateReader,
    StateUnreadable,
    canonical_text,
    recorded_state,
    rules_fingerprint,
    structure_fingerprint,
    text_fingerprint,
)
from factai.store import Archive

from .accumulation import anchored_record

# The place of a reply none of which could be read, before its elements.
_WHOLE_REPLY = 0


@dataclass(frozen=True)
class Replayed:
    """The elements of a reply, by place, as recorded and as the replay gives them.

    The place 0 is the whole reply, when none of it could be read.
    """

    recorded: Mapping[int, object]
    replayed: Mapping[int, object]
    # Whether their texts may come out: a replay does not read the current state, so
    # only when every text the observation read was hidden by the current rules.
    texts_shown: bool

    @property
    def differing(self) -> tuple[int, ...]:
        """The places whose elements differ, compared in their canonical serialization."""
        return tuple(
            sorted(
                number
                for number in self.recorded.keys() | self.replayed.keys()
                if _written(self.recorded.get(number))
                != _written(self.replayed.get(number))
            )
        )


@dataclass(frozen=True)
class ReadDifferently:
    """The state is now recorded as read otherwise: a difference would be the reading's."""

    # Fingerprints of the structure of the state: when observed, and now.
    recorded: str
    now: str


def replay(archive: Archive, observation: str) -> Replayed | ReadDifferently | None:
    """Replay an observation from its replies, without the model; None if there is none.

    Only the archive is read: the state is the one it records now. Raises
    reading.RecordUnreadable, findings.ClaimsUnreadable and corpus.StateUnreadable.
    """
    with archive.database.reading() as connection:
        made = reading.load(connection, observation)
        if made is None:
            return None
        recorded = findings.recorded(connection, archive.texts, observation)
    state = recorded_state(archive, made.identity.state)
    if state is None:
        # Kept while an observation refers to it: one missing is a damaged archive.
        raise StateUnreadable(made.identity.state)
    now = structure_fingerprint(state)
    if now != made.state_structure:
        return ReadDifferently(made.state_structure, now)
    replayed = anchored_record(
        made.identity,
        made.cause,
        made.record,
        archive.texts.read,
        state=state,
        reader=StateReader(state, archive),
    )
    current = rules_fingerprint()
    return Replayed(
        MappingProxyType(_by_place(recorded)),
        MappingProxyType(_by_place(replayed)),
        all(one.rules_fingerprint == current for one in made.record.readings),
    )


def _written(element: object) -> str | None:
    # Compared as written, byte for byte, not as objects.
    return None if element is None else canonical_text(element)


def _by_place(anchored: findings.Anchored) -> dict[int, object]:
    """Return each element of a reply as it is recorded, by its place in the reply."""
    places: dict[int, object] = {}
    for claim in anchored.claims:
        places[claim.number] = findings.claim_object(claim)
    for element in anchored.unreadable:
        places[element.number] = {"unreadable": text_fingerprint(element.text)}
    if anchored.unreadable_reply is not None:
        places[_WHOLE_REPLY] = {"unreadable_reply": anchored.unreadable_reply}
    return places
