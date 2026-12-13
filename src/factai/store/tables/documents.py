"""What is computed once for each content of a document: its tree, its reserved text, its hidden form.

Three tables with three keys: a change recomputes only what depends on what changed.
"""

import sqlite3
from dataclasses import dataclass

CREATE = (
    # The tree of the units of a document, without their names.
    """
    CREATE TABLE doc_structure (
        bytes_fingerprint TEXT NOT NULL,
        producer TEXT NOT NULL,
        structure TEXT NOT NULL,
        PRIMARY KEY (bytes_fingerprint, producer)
    ) WITHOUT ROWID
    """,
    # The reserved stretches of a text: positions and kinds, never the text.
    """
    CREATE TABLE doc_detection (
        text_fingerprint TEXT NOT NULL,
        detectors INTEGER NOT NULL,
        succeeded INTEGER NOT NULL,
        candidates TEXT NOT NULL,
        PRIMARY KEY (text_fingerprint, detectors)
    ) WITHOUT ROWID
    """,
    # The units of a document with their names and its text with the reserved one hidden.
    """
    CREATE TABLE doc_obscured (
        bytes_fingerprint TEXT NOT NULL,
        path BLOB NOT NULL,
        producer TEXT NOT NULL,
        rules_fingerprint TEXT NOT NULL,
        format TEXT NOT NULL,
        format_reason TEXT,
        readable INTEGER NOT NULL,
        obscured_fingerprint TEXT,
        text TEXT,
        units TEXT,
        PRIMARY KEY (bytes_fingerprint, path, producer, rules_fingerprint)
    ) WITHOUT ROWID
    """,
)


@dataclass(frozen=True, slots=True)
class StoredDetection:
    succeeded: bool
    # The stretches found, as the text that lists them.
    candidates: str


@dataclass(frozen=True, slots=True)
class StoredObscuring:
    format: str
    format_reason: str | None
    readable: bool
    # The three are None for a document that is not readable: nothing of it is kept.
    obscured_fingerprint: str | None
    # Fingerprints of stored texts: the hidden form of the document, the list of its units.
    text: str | None
    units: str | None


def kept_text_names(connection: sqlite3.Connection) -> frozenset[str]:
    """Return the fingerprints of every stored text the documents of the states use."""
    rows = connection.execute(
        "SELECT structure FROM doc_structure"
        " UNION SELECT text FROM doc_obscured WHERE text IS NOT NULL"
        " UNION SELECT units FROM doc_obscured WHERE units IS NOT NULL"
    ).fetchall()
    return frozenset(row[0] for row in rows)


def read_structure(
    connection: sqlite3.Connection, bytes_fingerprint: str, producer: str
) -> str | None:
    """Return the fingerprint of the stored text of a tree, or None if it was never computed."""
    row = connection.execute(
        "SELECT structure FROM doc_structure"
        " WHERE bytes_fingerprint = ? AND producer = ?",
        (bytes_fingerprint, producer),
    ).fetchone()
    return None if row is None else str(row[0])


def write_structure(
    connection: sqlite3.Connection,
    bytes_fingerprint: str,
    producer: str,
    structure: str,
) -> None:
    connection.execute(
        "INSERT OR REPLACE INTO doc_structure VALUES (?, ?, ?)",
        (bytes_fingerprint, producer, structure),
    )


def read_detection(
    connection: sqlite3.Connection, text_fingerprint: str, detectors: int
) -> StoredDetection | None:
    row = connection.execute(
        "SELECT succeeded, candidates FROM doc_detection"
        " WHERE text_fingerprint = ? AND detectors = ?",
        (text_fingerprint, detectors),
    ).fetchone()
    return None if row is None else StoredDetection(bool(row[0]), row[1])


def write_detection(
    connection: sqlite3.Connection,
    text_fingerprint: str,
    detectors: int,
    detection: StoredDetection,
) -> None:
    connection.execute(
        "INSERT OR REPLACE INTO doc_detection VALUES (?, ?, ?, ?)",
        (text_fingerprint, detectors, detection.succeeded, detection.candidates),
    )


def read_obscuring(
    connection: sqlite3.Connection,
    bytes_fingerprint: str,
    path: bytes,
    producer: str,
    rules_fingerprint: str,
) -> StoredObscuring | None:
    row = connection.execute(
        "SELECT format, format_reason, readable, obscured_fingerprint, text, units"
        " FROM doc_obscured WHERE bytes_fingerprint = ? AND path = ?"
        " AND producer = ? AND rules_fingerprint = ?",
        (bytes_fingerprint, path, producer, rules_fingerprint),
    ).fetchone()
    if row is None:
        return None
    return StoredObscuring(row[0], row[1], bool(row[2]), row[3], row[4], row[5])


def write_obscuring(
    connection: sqlite3.Connection,
    bytes_fingerprint: str,
    path: bytes,
    producer: str,
    rules_fingerprint: str,
    obscuring: StoredObscuring,
) -> None:
    connection.execute(
        "INSERT OR REPLACE INTO doc_obscured VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            bytes_fingerprint,
            path,
            producer,
            rules_fingerprint,
            obscuring.format,
            obscuring.format_reason,
            obscuring.readable,
            obscuring.obscured_fingerprint,
            obscuring.text,
            obscuring.units,
        ),
    )


def read_hidden_by(
    connection: sqlite3.Connection,
    bytes_fingerprint: str,
    path: bytes,
    obscured_fingerprint: str | None,
) -> tuple[tuple[str, str], ...]:
    """Return each producer and set of rules that gave a document this hidden form."""
    rows = connection.execute(
        "SELECT producer, rules_fingerprint FROM doc_obscured"
        " WHERE bytes_fingerprint = ? AND path = ? AND obscured_fingerprint IS ?"
        " ORDER BY producer, rules_fingerprint",
        (bytes_fingerprint, path, obscured_fingerprint),
    ).fetchall()
    return tuple((row[0], row[1]) for row in rows)
