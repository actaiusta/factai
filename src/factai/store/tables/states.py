"""The states that were indexed: for each, the files it is made of."""

import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass

CREATE = (
    """
    CREATE TABLE states (
        id TEXT NOT NULL PRIMARY KEY,
        revision TEXT NOT NULL,
        uncommitted TEXT,
        object_format TEXT NOT NULL,
        indexed_at TEXT NOT NULL
    ) WITHOUT ROWID
    """,
    """
    CREATE TABLE state_documents (
        state TEXT NOT NULL REFERENCES states (id) ON DELETE CASCADE,
        path BLOB NOT NULL,
        bytes_fingerprint TEXT,
        obscured_fingerprint TEXT,
        format TEXT,
        format_reason TEXT,
        exclusion TEXT,
        readable INTEGER,
        not_document TEXT,
        path_status TEXT,
        PRIMARY KEY (state, path)
    ) WITHOUT ROWID
    """,
)


@dataclass(frozen=True, slots=True)
class StoredState:
    id: str
    revision: str
    # The fingerprint of the changes not committed; None when there are none.
    uncommitted: str | None
    object_format: str
    indexed_at: str


@dataclass(frozen=True, slots=True)
class StoredStateFile:
    """One path of a state: a document, a file that is not one, or a deleted file."""

    # In its bytes: the path of a file that is not a document need not be valid UTF-8.
    path: bytes
    bytes_fingerprint: str | None = None
    obscured_fingerprint: str | None = None
    format: str | None = None
    format_reason: str | None = None
    exclusion: str | None = None
    readable: bool | None = None
    not_document: str | None = None
    path_status: str | None = None


def read_state(connection: sqlite3.Connection, state: str) -> StoredState | None:
    row = connection.execute(
        "SELECT id, revision, uncommitted, object_format, indexed_at"
        " FROM states WHERE id = ?",
        (state,),
    ).fetchone()
    return None if row is None else StoredState(*row)


def read_state_files(
    connection: sqlite3.Connection, state: str
) -> tuple[StoredStateFile, ...]:
    """Return the files of a state, in the order of their paths."""
    rows = connection.execute(
        "SELECT path, bytes_fingerprint, obscured_fingerprint, format, format_reason,"
        " exclusion, readable, not_document, path_status"
        " FROM state_documents WHERE state = ? ORDER BY path",
        (state,),
    ).fetchall()
    return tuple(
        StoredStateFile(
            row[0],
            row[1],
            row[2],
            row[3],
            row[4],
            row[5],
            None if row[6] is None else bool(row[6]),
            row[7],
            row[8],
        )
        for row in rows
    )


def write_state(
    connection: sqlite3.Connection, state: StoredState, files: Iterable[StoredStateFile]
) -> None:
    """Record a state with its files, in place of what was recorded of it before.

    What was worked out on the state as it was read before goes with it: an
    observation found valid then need not be valid in the state as it is read now.
    """
    connection.execute("DELETE FROM state_documents WHERE state = ?", (state.id,))
    connection.execute("DELETE FROM validity WHERE state = ?", (state.id,))
    # Changed in place: replacing the row would drop what refers to it with a
    # cascade, and the line above would no longer be what decides.
    connection.execute(
        "INSERT INTO states VALUES (?, ?, ?, ?, ?) ON CONFLICT (id) DO UPDATE SET"
        " revision = excluded.revision, uncommitted = excluded.uncommitted,"
        " object_format = excluded.object_format, indexed_at = excluded.indexed_at",
        (
            state.id,
            state.revision,
            state.uncommitted,
            state.object_format,
            state.indexed_at,
        ),
    )
    connection.executemany(
        "INSERT INTO state_documents VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            (
                state.id,
                file.path,
                file.bytes_fingerprint,
                file.obscured_fingerprint,
                file.format,
                file.format_reason,
                file.exclusion,
                file.readable,
                file.not_document,
                file.path_status,
            )
            for file in files
        ),
    )


def forget_unused_states(
    connection: sqlite3.Connection, keep: int, current: str
) -> None:
    """Drop the states no observation refers to, but for the last ones indexed."""
    connection.execute(
        "DELETE FROM states WHERE id != ?"
        " AND id NOT IN (SELECT state FROM observations)"
        " AND id NOT IN"
        " (SELECT id FROM states ORDER BY indexed_at DESC, id DESC LIMIT ?)",
        (current, keep),
    )
