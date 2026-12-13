"""Tests of the tables that keep the observations and whether they still hold."""

import os
import sqlite3
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest

from factai.store import Archive, open_archive
from factai.store.tables import observations, states, validity
from factai.store.tables.observations import (
    StoredCoverage,
    StoredObservation,
    StoredReading,
    StoredStep,
)
from factai.store.tables.states import StoredState, StoredStateFile
from factai.store.tables.validity import StoredValidity

STATE = StoredState("a" * 40, "a" * 40, None, "sha1", "2026-11-14T09:30:00+00:00")
FILE = StoredStateFile(b"README.md", "b" * 64, "f" * 64, "markdown", None, None, True)
BASE = "1" * 64
OBSERVATION = StoredObservation(
    id="O-111111111111",
    base_identity=BASE,
    run=1,
    state=STATE.id,
    state_structure="5" * 64,
    identity='{"state":"…"}',
    status="complete",
    cause=None,
    created_at="2026-11-15T10:00:00+00:00",
    factai_version="0.1.0",
)
STEPS = (
    StoredStep(
        1, "selection", start="main:uv.lock", outcome="excluded", reason="lockfile"
    ),
    StoredStep(
        2, "reading", start="main:README.md", outcome="read", size=120, reading=1
    ),
    StoredStep(
        3,
        "response",
        parts='[["system","contract","c"]]',
        provider="local",
        model="m",
        temperature="0",
        max_output_tokens=6000,
        estimated_tokens=900,
        input_tokens=870,
        output_tokens=40,
        duration_ms=1200,
        finish_reason="stop",
        provider_finish_reason="stop",
        response="9" * 64,
    ),
)
READING = StoredReading(
    number=1,
    key="main:README.md",
    document="README.md",
    bytes_fingerprint="b" * 64,
    document_fingerprint="f" * 64,
    producer="markdown/1",
    rules_fingerprint="e" * 64,
    starts=0,
    ends=480,
    dropped=0,
    first_line=1,
    last_line=12,
    fingerprint="7" * 64,
    map="[]",
)
COVERAGE = (
    StoredCoverage("main:README.md", "read", None, "full", "main:README.md", False),
    StoredCoverage("main:uv.lock", "excluded", "lockfile"),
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
        with opened.database.transaction() as connection:
            states.write_state(connection, STATE, [FILE])
        yield opened


def record(archive: Archive, observation: StoredObservation = OBSERVATION) -> None:
    with archive.database.transaction() as connection:
        observations.write_observation(
            connection, observation, STEPS, [READING], COVERAGE
        )


def test_observation_is_read_back_whole_with_its_steps_in_their_sequence(
    archive: Archive,
) -> None:
    with archive.database.transaction() as connection:
        observations.write_observation(
            connection, OBSERVATION, reversed(STEPS), [READING], reversed(COVERAGE)
        )

    with archive.database.reading() as connection:
        found = (
            observations.read_observation(connection, OBSERVATION.id),
            observations.read_steps(connection, OBSERVATION.id),
            observations.read_readings(connection, OBSERVATION.id),
            observations.read_coverage(connection, OBSERVATION.id),
            observations.read_observation(connection, "O-000000000000"),
        )

    assert found == (OBSERVATION, STEPS, (READING,), COVERAGE, None)


def test_observation_of_a_state_the_archive_does_not_hold_is_refused(
    archive: Archive,
) -> None:
    """Whoever reads an observation finds the state it was made in."""
    elsewhere = replace(OBSERVATION, state="c" * 40)

    with pytest.raises(sqlite3.IntegrityError):
        record(archive, elsewhere)

    with archive.database.reading() as connection:
        assert observations.read_observation(connection, OBSERVATION.id) is None
        assert observations.read_steps(connection, OBSERVATION.id) == ()


def test_runs_of_one_question_are_told_apart_and_none_takes_the_place_of_another(
    archive: Archive,
) -> None:
    second = replace(OBSERVATION, id="O-222222222222", run=2)
    record(archive)
    record(archive, second)

    with archive.database.reading() as connection:
        runs = observations.read_runs(connection, BASE)
        highest = observations.last_run(connection, BASE)
        of_another_question = observations.last_run(connection, "2" * 64)
    # Two processes that asked the same at once both worked out the same run.
    with pytest.raises(sqlite3.IntegrityError):
        record(archive, replace(OBSERVATION, id="O-333333333333", run=2))

    assert (runs, highest, of_another_question) == ((second, OBSERVATION), 2, 0)


def test_state_read_again_keeps_its_observations_and_loses_what_was_worked_out_on_it(
    archive: Archive,
) -> None:
    """A validity found on the state as it was read before says nothing of it now."""
    other = replace(STATE, id="d" * 40, revision="d" * 40)
    record(archive)
    with archive.database.transaction() as connection:
        states.write_state(connection, other, [FILE])
        for state in (STATE.id, other.id):
            validity.write_validity(
                connection, StoredValidity(OBSERVATION.id, state, True, "[]")
            )

    read_again = replace(STATE, indexed_at="2026-11-20T08:00:00+00:00")
    changed = replace(FILE, obscured_fingerprint="0" * 64)
    with archive.database.transaction() as connection:
        states.write_state(connection, read_again, [changed])

    with archive.database.reading() as connection:
        assert states.read_state(connection, STATE.id) == read_again
        assert states.read_state_files(connection, STATE.id) == (changed,)
        assert observations.read_observation(connection, OBSERVATION.id) == OBSERVATION
        assert observations.read_readings(connection, OBSERVATION.id) == (READING,)
        assert validity.read_validity(connection, OBSERVATION.id, STATE.id) is None
        assert validity.read_validity(
            connection, OBSERVATION.id, other.id
        ) == StoredValidity(OBSERVATION.id, other.id, True, "[]")


def test_validity_worked_out_again_takes_the_place_of_the_one_before(
    archive: Archive,
) -> None:
    record(archive)
    decayed = StoredValidity(OBSERVATION.id, STATE.id, False, '[[1,"k",["changed"]]]')
    with archive.database.transaction() as connection:
        validity.write_validity(
            connection, StoredValidity(OBSERVATION.id, STATE.id, True, "[]")
        )
        validity.write_validity(connection, decayed)

    with archive.database.reading() as connection:
        assert validity.read_validity(connection, OBSERVATION.id, STATE.id) == decayed


def test_only_states_neither_cited_nor_recent_nor_current_are_dropped(
    archive: Archive,
) -> None:
    record(archive)  # cites STATE, the oldest
    later = [
        StoredState(
            f"{n:040d}", f"{n:040d}", None, "sha1", f"2026-11-15T0{n}:00:00+00:00"
        )
        for n in range(1, 6)
    ]
    current = later[0]
    with archive.database.transaction() as connection:
        for state in later:
            states.write_state(connection, state, [FILE])
        validity.write_validity(
            connection, StoredValidity(OBSERVATION.id, later[1].id, True, "[]")
        )

    with archive.database.transaction() as connection:
        states.forget_unused_states(connection, keep=2, current=current.id)

    with archive.database.reading() as connection:
        kept = [
            state.id
            for state in (STATE, *later)
            if states.read_state(connection, state.id) is not None
        ]
        dropped = later[1].id
        left_of_dropped = (
            states.read_state_files(connection, dropped),
            validity.read_validity(connection, OBSERVATION.id, dropped),
        )

    assert kept == [STATE.id, current.id, later[3].id, later[4].id]
    assert left_of_dropped == ((), None)
