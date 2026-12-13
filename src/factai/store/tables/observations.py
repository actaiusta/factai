"""The observations: what was asked, what was read for it, what the model was sent."""

import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass

from .prefix import bounds

CREATE = (
    """
    CREATE TABLE observations (
        id TEXT NOT NULL PRIMARY KEY,
        base_identity TEXT NOT NULL,
        run INTEGER NOT NULL,
        state TEXT NOT NULL REFERENCES states (id),
        state_structure TEXT NOT NULL,
        identity TEXT NOT NULL,
        status TEXT NOT NULL,
        cause TEXT,
        created_at TEXT NOT NULL,
        factai_version TEXT NOT NULL,
        UNIQUE (base_identity, run)
    ) WITHOUT ROWID
    """,
    """
    CREATE TABLE record_steps (
        observation TEXT NOT NULL REFERENCES observations (id) ON DELETE CASCADE,
        sequence INTEGER NOT NULL,
        phase TEXT NOT NULL,
        start TEXT,
        outcome TEXT,
        reason TEXT,
        via TEXT,
        size INTEGER,
        reading INTEGER,
        parts TEXT,
        provider TEXT,
        model TEXT,
        temperature TEXT,
        max_output_tokens INTEGER,
        estimated_tokens INTEGER,
        input_tokens INTEGER,
        output_tokens INTEGER,
        duration_ms INTEGER,
        finish_reason TEXT,
        provider_finish_reason TEXT,
        response TEXT,
        error TEXT,
        terms TEXT,
        PRIMARY KEY (observation, sequence)
    ) WITHOUT ROWID
    """,
    """
    CREATE TABLE readings (
        observation TEXT NOT NULL REFERENCES observations (id) ON DELETE CASCADE,
        number INTEGER NOT NULL,
        key TEXT NOT NULL,
        document TEXT NOT NULL,
        bytes_fingerprint TEXT NOT NULL,
        document_fingerprint TEXT NOT NULL,
        producer TEXT NOT NULL,
        rules_fingerprint TEXT NOT NULL,
        starts INTEGER NOT NULL,
        ends INTEGER NOT NULL,
        dropped INTEGER NOT NULL,
        first_line INTEGER NOT NULL,
        last_line INTEGER NOT NULL,
        fingerprint TEXT NOT NULL,
        map TEXT NOT NULL,
        PRIMARY KEY (observation, number)
    ) WITHOUT ROWID
    """,
    # A changed file leads to the observations that read it, and to no other.
    "CREATE INDEX readings_by_document ON readings (document)",
    """
    CREATE TABLE coverage (
        observation TEXT NOT NULL REFERENCES observations (id) ON DELETE CASCADE,
        key TEXT NOT NULL,
        outcome TEXT NOT NULL,
        reason TEXT,
        representation TEXT,
        via TEXT,
        placeholders INTEGER,
        PRIMARY KEY (observation, key)
    ) WITHOUT ROWID
    """,
)


@dataclass(frozen=True, slots=True)
class StoredObservation:
    id: str
    # The fingerprint of what was asked, of what and how: the same for every run.
    base_identity: str
    run: int
    state: str
    # The fingerprint of how the state was read when the observation was made.
    state_structure: str
    # What `base_identity` is the fingerprint of, as it is written.
    identity: str
    status: str
    cause: str | None
    created_at: str
    factai_version: str


@dataclass(frozen=True, slots=True)
class StoredStep:
    """One step of an observation: a starting point settled, or a request to the model."""

    sequence: int
    phase: str
    # Of a starting point: what became of it.
    start: str | None = None
    outcome: str | None = None
    reason: str | None = None
    via: str | None = None
    size: int | None = None
    reading: int | None = None
    # Of a request: what was sent, by fingerprint, and what came back.
    parts: str | None = None
    provider: str | None = None
    model: str | None = None
    temperature: str | None = None
    max_output_tokens: int | None = None
    estimated_tokens: int | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    duration_ms: int | None = None
    finish_reason: str | None = None
    provider_finish_reason: str | None = None
    response: str | None = None
    error: str | None = None
    # Of a request that was not sent: the numbers it was decided on.
    terms: str | None = None


@dataclass(frozen=True, slots=True)
class StoredReading:
    """A unit sent to the model, with what tells whether it is still the same."""

    number: int
    key: str
    document: str
    bytes_fingerprint: str
    document_fingerprint: str
    producer: str
    rules_fingerprint: str
    starts: int
    ends: int
    # Line ends the document has after the first placeholder and the reading has not.
    dropped: int
    first_line: int
    last_line: int
    fingerprint: str
    map: str


@dataclass(frozen=True, slots=True)
class StoredCoverage:
    key: str
    outcome: str
    reason: str | None = None
    representation: str | None = None
    via: str | None = None
    placeholders: bool | None = None


def last_run(connection: sqlite3.Connection, base_identity: str) -> int:
    """Return the highest run recorded for a base identity; 0 when there is none."""
    (highest,) = connection.execute(
        "SELECT coalesce(max(run), 0) FROM observations WHERE base_identity = ?",
        (base_identity,),
    ).fetchone()
    return int(highest)


def write_observation(
    connection: sqlite3.Connection,
    observation: StoredObservation,
    steps: Iterable[StoredStep],
    readings: Iterable[StoredReading],
    coverage: Iterable[StoredCoverage],
) -> None:
    """Record an observation whole; to be run inside one transaction."""
    connection.execute(
        "INSERT INTO observations VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            observation.id,
            observation.base_identity,
            observation.run,
            observation.state,
            observation.state_structure,
            observation.identity,
            observation.status,
            observation.cause,
            observation.created_at,
            observation.factai_version,
        ),
    )
    connection.executemany(
        "INSERT INTO record_steps VALUES"
        " (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            (
                observation.id,
                step.sequence,
                step.phase,
                step.start,
                step.outcome,
                step.reason,
                step.via,
                step.size,
                step.reading,
                step.parts,
                step.provider,
                step.model,
                step.temperature,
                step.max_output_tokens,
                step.estimated_tokens,
                step.input_tokens,
                step.output_tokens,
                step.duration_ms,
                step.finish_reason,
                step.provider_finish_reason,
                step.response,
                step.error,
                step.terms,
            )
            for step in steps
        ),
    )
    connection.executemany(
        "INSERT INTO readings VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            (
                observation.id,
                reading.number,
                reading.key,
                reading.document,
                reading.bytes_fingerprint,
                reading.document_fingerprint,
                reading.producer,
                reading.rules_fingerprint,
                reading.starts,
                reading.ends,
                reading.dropped,
                reading.first_line,
                reading.last_line,
                reading.fingerprint,
                reading.map,
            )
            for reading in readings
        ),
    )
    connection.executemany(
        "INSERT INTO coverage VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            (
                observation.id,
                covered.key,
                covered.outcome,
                covered.reason,
                covered.representation,
                covered.via,
                covered.placeholders,
            )
            for covered in coverage
        ),
    )


def read_observation(
    connection: sqlite3.Connection, observation: str
) -> StoredObservation | None:
    row = connection.execute(
        "SELECT id, base_identity, run, state, state_structure, identity, status, cause,"
        " created_at, factai_version FROM observations WHERE id = ?",
        (observation,),
    ).fetchone()
    return None if row is None else StoredObservation(*row)


def delete_observation(connection: sqlite3.Connection, observation: str) -> None:
    """Remove an observation and, with it, every row that belongs to it alone."""
    connection.execute("DELETE FROM observations WHERE id = ?", (observation,))


def read_observation_names(connection: sqlite3.Connection) -> tuple[str, ...]:
    """Return the name of every observation, the earliest first."""
    rows = connection.execute(
        "SELECT id FROM observations ORDER BY created_at, id"
    ).fetchall()
    return tuple(row[0] for row in rows)


def count_and_latest(connection: sqlite3.Connection) -> tuple[int, str | None]:
    """Return how many observations there are, and when the latest was made, as kept."""
    count, latest = connection.execute(
        "SELECT count(*), max(created_at) FROM observations"
    ).fetchone()
    return count, latest


def observation_names_from(
    connection: sqlite3.Connection, prefix: str, most: int
) -> tuple[str, ...]:
    """Return at most so many names of observations that start with a prefix, in their order."""
    rows = connection.execute(
        "SELECT id FROM observations WHERE id >= ? AND id < ? ORDER BY id LIMIT ?",
        (*bounds(prefix), most),
    ).fetchall()
    return tuple(row[0] for row in rows)


def read_rules_used(connection: sqlite3.Connection) -> tuple[tuple[str, str], ...]:
    """Return each observation with each set of protection rules its readings were hidden by."""
    rows = connection.execute(
        "SELECT DISTINCT observation, rules_fingerprint FROM readings"
        " ORDER BY observation, rules_fingerprint"
    ).fetchall()
    return tuple((row[0], row[1]) for row in rows)


def read_runs(
    connection: sqlite3.Connection, base_identity: str
) -> tuple[StoredObservation, ...]:
    """Return the observations with a base identity, the latest run first."""
    rows = connection.execute(
        "SELECT id, base_identity, run, state, state_structure, identity, status, cause,"
        " created_at, factai_version FROM observations WHERE base_identity = ?"
        " ORDER BY run DESC",
        (base_identity,),
    ).fetchall()
    return tuple(StoredObservation(*row) for row in rows)


def read_steps(
    connection: sqlite3.Connection, observation: str
) -> tuple[StoredStep, ...]:
    """Return the steps of an observation, in their sequence."""
    rows = connection.execute(
        "SELECT sequence, phase, start, outcome, reason, via, size, reading, parts,"
        " provider, model, temperature, max_output_tokens, estimated_tokens,"
        " input_tokens, output_tokens, duration_ms, finish_reason,"
        " provider_finish_reason, response, error, terms"
        " FROM record_steps WHERE observation = ? ORDER BY sequence",
        (observation,),
    ).fetchall()
    return tuple(StoredStep(*row) for row in rows)


def read_readings(
    connection: sqlite3.Connection, observation: str
) -> tuple[StoredReading, ...]:
    """Return the readings of an observation, in the order they were sent."""
    rows = connection.execute(
        "SELECT number, key, document, bytes_fingerprint, document_fingerprint,"
        " producer, rules_fingerprint, starts, ends, dropped, first_line, last_line,"
        " fingerprint, map FROM readings WHERE observation = ? ORDER BY number",
        (observation,),
    ).fetchall()
    return tuple(StoredReading(*row) for row in rows)


def read_coverage(
    connection: sqlite3.Connection, observation: str
) -> tuple[StoredCoverage, ...]:
    """Return what an observation says of each unit it does not leave unmentioned."""
    rows = connection.execute(
        "SELECT key, outcome, reason, representation, via, placeholders"
        " FROM coverage WHERE observation = ? ORDER BY key",
        (observation,),
    ).fetchall()
    return tuple(
        StoredCoverage(
            row[0],
            row[1],
            row[2],
            row[3],
            row[4],
            None if row[5] is None else bool(row[5]),
        )
        for row in rows
    )
