"""An observation read back from the archive, and the requests it made, rebuilt."""

import sqlite3
from datetime import datetime

from factai.providers import Message, Role
from factai.store import StoredTexts
from factai.store.tables import observations as tables
from factai.store.tables.observations import StoredObservation

from .. import prompt
from ..identity import IdentityUnreadable, read_identity
from ..outcome import Cause, Status
from .model import Observation, PartKind, Request
from .rows import record_of


class RecordUnreadable(Exception):
    """What the archive keeps of an observation cannot be read back."""

    def __init__(self, observation: str) -> None:
        super().__init__(observation)
        self.observation = observation


def load(connection: sqlite3.Connection, observation: str) -> Observation | None:
    """Return an observation of the archive, or None; raise RecordUnreadable."""
    stored = tables.read_observation(connection, observation)
    return None if stored is None else loaded(connection, stored)


def loaded(connection: sqlite3.Connection, stored: StoredObservation) -> Observation:
    """Return the observation of a row, with its record; raise RecordUnreadable."""
    try:
        return Observation(
            id=stored.id,
            run=stored.run,
            identity=read_identity(stored.identity),
            state_structure=stored.state_structure,
            status=Status(stored.status),
            cause=None if stored.cause is None else Cause(stored.cause),
            created_at=datetime.fromisoformat(stored.created_at),
            factai_version=stored.factai_version,
            record=record_of(
                tables.read_steps(connection, stored.id),
                tables.read_readings(connection, stored.id),
                tables.read_coverage(connection, stored.id),
            ),
        )
    except (ValueError, KeyError, TypeError, IdentityUnreadable):
        # Not chained: the error may hold a text of the record.
        raise RecordUnreadable(stored.id) from None


def messages_of(
    observation: Observation, request: Request, texts: StoredTexts
) -> tuple[Message, ...]:
    """Rebuild the messages of a request from the record, as they were sent."""
    readings = iter(observation.record.readings)
    messages: list[tuple[str, list[str]]] = []
    for part in request.parts:
        text = texts.read(part.fingerprint)
        if part.kind is PartKind.READING:
            read = next(readings)
            text = prompt.reading_block(
                read.number, read.key, read.lines, text, read.fingerprint
            )
        if not messages or messages[-1][0] != part.message:
            messages.append((part.message, []))
        messages[-1][1].append(text)
    return tuple(Message(Role(role), prompt.message(parts)) for role, parts in messages)
