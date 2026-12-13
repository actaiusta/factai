"""Tests of the tables that keep what is computed of documents, and the states indexed."""

import os
import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest

from factai.store import Archive, open_archive
from factai.store.tables import documents, states
from factai.store.tables.documents import StoredDetection, StoredObscuring
from factai.store.tables.states import StoredState, StoredStateFile

BYTES, TEXT, OTHER = "b" * 64, "c" * 64, "d" * 64
PRODUCER = "python/1 python3.13"
RULES = "e" * 64
OBSCURING = StoredObscuring("python", None, True, "f" * 64, "1" * 64, "2" * 64)
STATE = StoredState("a" * 40, "a" * 40, None, "sha1", "2026-11-14T09:30:00+00:00")
FILES = (
    StoredStateFile(b"README.md", BYTES, "f" * 64, "markdown", None, None, True),
    StoredStateFile(
        b"caf\xe9.md", not_document="unsupported_path", path_status="added"
    ),
    StoredStateFile(b"old.txt", path_status="deleted"),
    StoredStateFile(b"uv.lock", OTHER, None, "text", None, "lockfile", False),
)


@pytest.fixture
def archive(tmp_path: Path) -> Iterator[Archive]:
    with open_archive(
        Path("/home/anna/project/.git"),
        environment={"XDG_DATA_HOME": str(tmp_path)},
        home=Path("/nonexistent"),
        user_id=os.getuid(),
        created_by="0.1.0",
    ) as opened:
        yield opened


def test_new_archive_has_every_table_of_its_schema(archive: Archive) -> None:
    with archive.database.reading() as connection:
        tables = {
            name
            for (name,) in connection.execute(
                "SELECT name FROM sqlite_schema WHERE type = 'table'"
            )
        }

    assert tables == {
        "meta",
        "doc_structure",
        "doc_detection",
        "doc_obscured",
        "states",
        "state_documents",
        "observations",
        "record_steps",
        "readings",
        "coverage",
        "validity",
        "claims",
        "unreadable",
        "findings",
        "finding_supports",
    }


def test_each_computation_is_found_again_only_by_its_whole_key(
    archive: Archive,
) -> None:
    """A change of the producer or of the rules must not find what was computed before it."""
    failed = StoredDetection(succeeded=False, candidates="[]")
    with archive.database.transaction() as connection:
        documents.write_structure(connection, BYTES, PRODUCER, TEXT)
        documents.write_detection(connection, TEXT, 1, failed)
        documents.write_obscuring(
            connection, BYTES, b"src/app.py", PRODUCER, RULES, OBSCURING
        )

    with archive.database.reading() as connection:
        found = (
            documents.read_structure(connection, BYTES, PRODUCER),
            documents.read_detection(connection, TEXT, 1),
            documents.read_obscuring(connection, BYTES, b"src/app.py", PRODUCER, RULES),
        )
        not_found = (
            documents.read_structure(connection, BYTES, "python/1 python3.12"),
            documents.read_structure(connection, OTHER, PRODUCER),
            documents.read_detection(connection, TEXT, 2),
            documents.read_detection(connection, OTHER, 1),
            documents.read_obscuring(
                connection, BYTES, b"src/main.py", PRODUCER, RULES
            ),
            documents.read_obscuring(connection, BYTES, b"src/app.py", PRODUCER, OTHER),
            documents.read_obscuring(
                connection, BYTES, b"src/app.py", "python/2", RULES
            ),
            documents.read_obscuring(connection, OTHER, b"src/app.py", PRODUCER, RULES),
        )

    assert found == (TEXT, failed, OBSCURING)
    assert not_found == (None,) * 8


def test_computation_written_again_takes_the_place_of_the_one_before(
    archive: Archive,
) -> None:
    not_readable = StoredObscuring("text", None, False, None, None, None)
    with archive.database.transaction() as connection:
        documents.write_obscuring(
            connection, BYTES, b"a.py", PRODUCER, RULES, OBSCURING
        )
        documents.write_obscuring(
            connection, BYTES, b"a.py", PRODUCER, RULES, not_readable
        )

    with archive.database.reading() as connection:
        found = documents.read_obscuring(connection, BYTES, b"a.py", PRODUCER, RULES)

    assert found == not_readable


def test_state_is_read_back_with_its_files_in_the_order_of_their_paths(
    archive: Archive,
) -> None:
    with archive.database.transaction() as connection:
        states.write_state(connection, STATE, reversed(FILES))

    with archive.database.reading() as connection:
        found = states.read_state(connection, STATE.id)
        files = states.read_state_files(connection, STATE.id)
        unknown = states.read_state(connection, "0" * 40)

    assert (found, files, unknown) == (STATE, FILES, None)


def test_state_recorded_again_keeps_only_its_new_files(archive: Archive) -> None:
    other = StoredState("9" * 40, "9" * 40, None, "sha1", STATE.indexed_at)
    later = StoredState(
        STATE.id, STATE.revision, None, "sha1", "2026-12-01T00:00:00+00:00"
    )
    with archive.database.transaction() as connection:
        states.write_state(connection, STATE, FILES)
        states.write_state(connection, other, FILES[:1])
        states.write_state(connection, later, FILES[2:])

    with archive.database.reading() as connection:
        found = states.read_state(connection, STATE.id)
        files = states.read_state_files(connection, STATE.id)
        untouched = states.read_state_files(connection, other.id)

    assert (found, files, untouched) == (later, FILES[2:], FILES[:1])


def test_files_of_a_state_go_with_the_state(archive: Archive) -> None:
    with archive.database.transaction() as connection:
        states.write_state(connection, STATE, FILES)
        connection.execute("DELETE FROM states WHERE id = ?", (STATE.id,))

    with archive.database.reading() as connection:
        assert states.read_state_files(connection, STATE.id) == ()
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                "INSERT INTO state_documents (state, path) VALUES ('no such state', x'61')"
            )
