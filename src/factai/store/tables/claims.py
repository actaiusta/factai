"""The claims: every element of every reply, anchored or not, and what could not be read."""

import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass

from .prefix import bounds

CREATE = (
    """
    CREATE TABLE claims (
        id TEXT NOT NULL PRIMARY KEY,
        observation TEXT NOT NULL REFERENCES observations (id) ON DELETE CASCADE,
        number INTEGER NOT NULL,
        turn INTEGER NOT NULL,
        statement TEXT NOT NULL,
        consequence TEXT NOT NULL,
        citations TEXT NOT NULL,
        state TEXT NOT NULL,
        needs TEXT NOT NULL,
        pertinence TEXT,
        finding TEXT REFERENCES findings (id),
        UNIQUE (observation, number)
    ) WITHOUT ROWID
    """,
    """
    CREATE TABLE unreadable (
        observation TEXT NOT NULL REFERENCES observations (id) ON DELETE CASCADE,
        position INTEGER NOT NULL,
        text TEXT NOT NULL,
        PRIMARY KEY (observation, position)
    ) WITHOUT ROWID
    """,
)

# The place, among the elements, of a reply none of which could be read.
WHOLE_REPLY = 0


@dataclass(frozen=True, slots=True)
class StoredClaim:
    id: str
    observation: str
    number: int
    turn: int
    statement: str
    consequence: str
    # The citations as written, each with its outcome.
    citations: str
    state: str
    needs: str
    pertinence: str | None
    finding: str | None


@dataclass(frozen=True, slots=True)
class StoredUnreadable:
    # The place of the element in the reply, from 1; 0 for the whole reply.
    position: int
    # The fingerprint of its text, kept with the texts.
    text: str


def write_claims(
    connection: sqlite3.Connection,
    claims: Iterable[StoredClaim],
) -> None:
    connection.executemany(
        "INSERT INTO claims VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            (
                claim.id,
                claim.observation,
                claim.number,
                claim.turn,
                claim.statement,
                claim.consequence,
                claim.citations,
                claim.state,
                claim.needs,
                claim.pertinence,
                claim.finding,
            )
            for claim in claims
        ),
    )


def write_unreadable(
    connection: sqlite3.Connection,
    observation: str,
    unreadable: Iterable[StoredUnreadable],
) -> None:
    connection.executemany(
        "INSERT INTO unreadable VALUES (?, ?, ?)",
        ((observation, one.position, one.text) for one in unreadable),
    )


def read_claims(
    connection: sqlite3.Connection, observation: str
) -> tuple[StoredClaim, ...]:
    """Return the claims of an observation, in the order of the reply."""
    rows = connection.execute(
        "SELECT id, observation, number, turn, statement, consequence, citations,"
        " state, needs, pertinence, finding FROM claims WHERE observation = ?"
        " ORDER BY number",
        (observation,),
    ).fetchall()
    return tuple(StoredClaim(*row) for row in rows)


def claim_names_from(
    connection: sqlite3.Connection, prefix: str, number: int, most: int
) -> tuple[str, ...]:
    """Return at most so many names of claims with a number that start with a prefix."""
    rows = connection.execute(
        "SELECT id FROM claims WHERE id >= ? AND id < ? AND number = ?"
        " ORDER BY id LIMIT ?",
        (*bounds(prefix), number, most),
    ).fetchall()
    return tuple(row[0] for row in rows)


def read_unreadable(
    connection: sqlite3.Connection, observation: str
) -> tuple[StoredUnreadable, ...]:
    rows = connection.execute(
        "SELECT position, text FROM unreadable WHERE observation = ? ORDER BY position",
        (observation,),
    ).fetchall()
    return tuple(StoredUnreadable(*row) for row in rows)
