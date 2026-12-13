"""What the archive says about itself: one row, written when the archive is created."""

import os
import sqlite3
from dataclasses import dataclass
from pathlib import Path

CREATE = (
    """
    CREATE TABLE meta (
        schema INTEGER NOT NULL,
        created_by TEXT NOT NULL,
        ids INTEGER NOT NULL,
        git_common_dir BLOB NOT NULL
    )
    """,
)


@dataclass(frozen=True, slots=True)
class ArchiveMeta:
    schema: int
    created_by: str
    ids: int
    # Kept because the name of the archive folder does not lead back to the repository.
    git_common_dir: Path


def write(connection: sqlite3.Connection, meta: ArchiveMeta) -> None:
    connection.execute(
        "INSERT INTO meta (schema, created_by, ids, git_common_dir) VALUES (?, ?, ?, ?)",
        # The path is kept in its bytes: it need not be valid UTF-8.
        (meta.schema, meta.created_by, meta.ids, os.fsencode(meta.git_common_dir)),
    )


def read(connection: sqlite3.Connection) -> ArchiveMeta | None:
    """Return the row of the table; None when the table is missing or has not one row."""
    exists = connection.execute(
        "SELECT 1 FROM sqlite_schema WHERE type = 'table' AND name = 'meta'"
    ).fetchone()
    if exists is None:
        return None
    rows = connection.execute(
        "SELECT schema, created_by, ids, git_common_dir FROM meta"
    ).fetchall()
    if len(rows) != 1:
        return None
    schema, created_by, ids, git_common_dir = rows[0]
    return ArchiveMeta(schema, created_by, ids, Path(os.fsdecode(git_common_dir)))
