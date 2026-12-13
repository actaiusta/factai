"""The findings: each fact once, with every claim that produced it."""

import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass

from .prefix import bounds

CREATE = (
    """
    CREATE TABLE findings (
        id TEXT NOT NULL PRIMARY KEY,
        statement TEXT NOT NULL,
        anchors TEXT NOT NULL,
        -- Checked when the transaction ends: the claim is written after its finding.
        claim TEXT NOT NULL REFERENCES claims (id) DEFERRABLE INITIALLY DEFERRED,
        first_seen TEXT NOT NULL
    ) WITHOUT ROWID
    """,
    """
    CREATE TABLE finding_supports (
        finding TEXT NOT NULL REFERENCES findings (id) ON DELETE CASCADE,
        claim TEXT NOT NULL REFERENCES claims (id) ON DELETE CASCADE,
        observation TEXT NOT NULL REFERENCES observations (id) ON DELETE CASCADE,
        lens_name TEXT NOT NULL,
        lens_version TEXT NOT NULL,
        lens_fingerprint TEXT NOT NULL,
        input_kind TEXT NOT NULL,
        question TEXT NOT NULL,
        pertinence TEXT,
        PRIMARY KEY (finding, claim)
    ) WITHOUT ROWID
    """,
    # From an observation to what it supports: to say what holds while it holds.
    "CREATE INDEX supports_by_observation ON finding_supports (observation)",
)


@dataclass(frozen=True, slots=True)
class StoredFinding:
    id: str
    # As the model wrote it in the first claim that produced the finding.
    statement: str
    # The anchors of that claim, in their order.
    anchors: str
    # That claim: the first written that produced the finding.
    claim: str
    # The state of the observation that produced it first.
    first_seen: str


@dataclass(frozen=True, slots=True)
class StoredSupport:
    finding: str
    claim: str
    observation: str
    lens_name: str
    lens_version: str
    lens_fingerprint: str
    input_kind: str
    question: str
    pertinence: str | None


@dataclass(frozen=True, slots=True)
class SupportRead:
    """A support with what is read of its claim and of its observation."""

    support: StoredSupport
    consequence: str


def write_findings(
    connection: sqlite3.Connection, findings: Iterable[StoredFinding]
) -> None:
    """Record findings; one that is already there stays as it was first seen."""
    connection.executemany(
        "INSERT INTO findings VALUES (?, ?, ?, ?, ?) ON CONFLICT (id) DO NOTHING",
        (
            (
                finding.id,
                finding.statement,
                finding.anchors,
                finding.claim,
                finding.first_seen,
            )
            for finding in findings
        ),
    )


def write_supports(
    connection: sqlite3.Connection, supports: Iterable[StoredSupport]
) -> None:
    connection.executemany(
        "INSERT INTO finding_supports VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            (
                support.finding,
                support.claim,
                support.observation,
                support.lens_name,
                support.lens_version,
                support.lens_fingerprint,
                support.input_kind,
                support.question,
                support.pertinence,
            )
            for support in supports
        ),
    )


def read_finding(connection: sqlite3.Connection, finding: str) -> StoredFinding | None:
    row = connection.execute(
        "SELECT id, statement, anchors, claim, first_seen FROM findings WHERE id = ?",
        (finding,),
    ).fetchone()
    return None if row is None else StoredFinding(*row)


def read_finding_names(connection: sqlite3.Connection) -> tuple[str, ...]:
    """Return the name of every finding, in their order."""
    rows = connection.execute("SELECT id FROM findings ORDER BY id").fetchall()
    return tuple(row[0] for row in rows)


def findings_supported_by(
    connection: sqlite3.Connection, observation: str
) -> tuple[str, ...]:
    """Return the findings an observation supports, in the order of their names."""
    rows = connection.execute(
        "SELECT DISTINCT finding FROM finding_supports WHERE observation = ?"
        " ORDER BY finding",
        (observation,),
    ).fetchall()
    return tuple(row[0] for row in rows)


def write_source(connection: sqlite3.Connection, finding: StoredFinding) -> None:
    """Replace the claim a finding takes its statement and anchors from."""
    connection.execute(
        "UPDATE findings SET statement = ?, anchors = ?, claim = ?, first_seen = ?"
        " WHERE id = ?",
        (
            finding.statement,
            finding.anchors,
            finding.claim,
            finding.first_seen,
            finding.id,
        ),
    )


def delete_unsupported(connection: sqlite3.Connection, findings: Iterable[str]) -> None:
    """Remove the findings named that no claim supports any more."""
    connection.executemany(
        "DELETE FROM findings WHERE id = ?"
        " AND NOT EXISTS (SELECT 1 FROM finding_supports WHERE finding = findings.id)",
        ((finding,) for finding in findings),
    )


def count_findings(connection: sqlite3.Connection) -> int:
    """Return how many findings the archive keeps."""
    (count,) = connection.execute("SELECT count(*) FROM findings").fetchone()
    return int(count)


def finding_names_from(
    connection: sqlite3.Connection, prefix: str, most: int
) -> tuple[str, ...]:
    """Return at most so many names of findings that start with a prefix, in their order."""
    rows = connection.execute(
        "SELECT id FROM findings WHERE id >= ? AND id < ? ORDER BY id LIMIT ?",
        (*bounds(prefix), most),
    ).fetchall()
    return tuple(row[0] for row in rows)


def read_supports(
    connection: sqlite3.Connection, finding: str
) -> tuple[SupportRead, ...]:
    """Return the supports of a finding, from the first observation that gave one."""
    rows = connection.execute(
        "SELECT s.finding, s.claim, s.observation, s.lens_name, s.lens_version,"
        " s.lens_fingerprint, s.input_kind, s.question, s.pertinence, c.consequence"
        " FROM finding_supports s"
        " JOIN claims c ON c.id = s.claim"
        " JOIN observations o ON o.id = s.observation"
        " WHERE s.finding = ? ORDER BY o.created_at, o.id, c.number",
        (finding,),
    ).fetchall()
    return tuple(SupportRead(StoredSupport(*row[:9]), row[9]) for row in rows)
