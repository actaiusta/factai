"""Whether each observation still holds in a state, kept once it is worked out."""

import sqlite3
from dataclasses import dataclass

CREATE = (
    """
    CREATE TABLE validity (
        observation TEXT NOT NULL REFERENCES observations (id) ON DELETE CASCADE,
        state TEXT NOT NULL REFERENCES states (id) ON DELETE CASCADE,
        valid INTEGER NOT NULL,
        reasons TEXT NOT NULL,
        PRIMARY KEY (observation, state)
    ) WITHOUT ROWID
    """,
)


@dataclass(frozen=True, slots=True)
class StoredValidity:
    observation: str
    state: str
    valid: bool
    # For each reading that no longer holds, why: empty when the observation is valid.
    reasons: str


def read_validity(
    connection: sqlite3.Connection, observation: str, state: str
) -> StoredValidity | None:
    row = connection.execute(
        "SELECT valid, reasons FROM validity WHERE observation = ? AND state = ?",
        (observation, state),
    ).fetchone()
    if row is None:
        return None
    return StoredValidity(observation, state, bool(row[0]), row[1])


def write_validity(connection: sqlite3.Connection, validity: StoredValidity) -> None:
    connection.execute(
        "INSERT OR REPLACE INTO validity VALUES (?, ?, ?, ?)",
        (validity.observation, validity.state, validity.valid, validity.reasons),
    )
