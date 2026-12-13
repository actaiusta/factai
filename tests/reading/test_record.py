"""Tests of the record: an observation is kept whole, and read back as it was made."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

import pytest

from factai import reading
from factai.corpus import structure_fingerprint
from factai.providers import ErrorKind, ProviderError
from factai.reading import RecordUnreadable
from factai.reading.identity import observation_id

TOKEN = "ghp_" + "a1B2c3D4e5F6g7H8i9J0" + "k1L2m3N4o5P6q7R8"
FILES = {
    "src/app.py": f'KEY = "{TOKEN}"\n\n\ndef send(request):\n    return request\n',
    "uv.lock": "version = 1\n",
    "notes.txt": "Notes.\n",
}
START = ["main:src/app.py", "main:notes.txt", "main:uv.lock"]
QUESTION = "What does send() do?"
TABLES = ("observations", "record_steps", "readings", "coverage")


def rows(corpus: Any) -> list[tuple[Any, ...]]:
    with corpus.archive.database.reading() as connection:
        return [
            tuple(row)
            for table in TABLES
            for row in connection.execute(f"SELECT * FROM {table}")  # noqa: S608
        ]


def test_observation_is_read_back_as_it_was_made(indexing: Any) -> None:
    corpus = indexing(FILES)
    observed, _ = corpus.observe(QUESTION, START, ["not json", indexing.answer()])

    written = corpus.record(observed)
    with corpus.archive.database.reading() as connection:
        found = reading.load(connection, written.id)
        unknown = reading.load(connection, "O-000000000000")

    assert found == written
    assert (written.identity, written.status, written.record) == (
        observed.identity,
        observed.status,
        observed.record,
    )
    assert (written.run, written.created_at, written.factai_version) == (
        1,
        indexing.moment,
        "0.1.0",
    )
    assert unknown is None
    # The map of what was hidden is kept: it tells, after a change of the rules,
    # which observations sent a text the new rules reserve.
    (replaced,) = found.record.readings[1].replaced
    assert (replaced.end - replaced.start, replaced.placeholder) == (
        len(TOKEN),
        "‹reserved: known token #1›",
    )


CUT = (
    "# Notes\n\n-----BEGIN PRIVATE KEY-----\n"
    "MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQC7VJTUt9Us8cKj\n"
    "## Later\n"
    "MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQC7VJTUt9Us8cKj\n"
    "-----END PRIVATE KEY-----\nAfter the key.\n"
)


def test_record_says_how_the_state_was_read_and_where_each_reading_is_in_its_document(
    indexing: Any,
) -> None:
    """The same commit may be read otherwise later: the record names the reading it saw."""
    corpus = indexing({**FILES, "notes.md": CUT})
    observed, _ = corpus.observe(
        QUESTION, ["main:notes.md::\u2026", "main:notes.txt"], [indexing.answer()]
    )

    written = corpus.record(observed)
    with corpus.archive.database.reading() as connection:
        found = reading.load(connection, written.id)

    assert found is not None
    assert found.state_structure == structure_fingerprint(corpus.state)
    # The section starts inside the key: two line ends of the key are before it.
    assert [one.dropped_after_first for one in found.record.readings] == [2, 0]


def test_requests_are_rebuilt_from_the_record_exactly_as_they_were_sent(
    indexing: Any,
) -> None:
    """Whoever looks into an observation sees what the model saw, to the character."""
    corpus = indexing(FILES)
    observed, provider = corpus.observe(
        QUESTION, START, ["not json", indexing.answer()]
    )
    written = corpus.record(observed)

    with corpus.archive.database.reading() as connection:
        found = reading.load(connection, written.id)
    assert found is not None
    rebuilt = [
        reading.messages_of(found, request, corpus.archive.texts)
        for request in found.record.requests
    ]

    assert rebuilt == [request.messages for request in provider.requests]
    assert len(rebuilt) == 2
    assert [
        corpus.archive.texts.read(request.response or "")
        for request in found.record.requests
    ] == ["not json", indexing.answer()]


def test_each_run_of_one_question_has_its_own_identifier(indexing: Any) -> None:
    corpus = indexing(FILES)
    observed, _ = corpus.observe(QUESTION, START, [indexing.answer()])

    first, second, third = (corpus.record(observed) for _ in range(3))

    assert (first.run, second.run, third.run) == (1, 2, 3)
    assert (first.id, second.id, third.id) == tuple(
        observation_id(observed.identity, run) for run in (1, 2, 3)
    )
    assert len({first.id, second.id, third.id}) == 3


def test_moment_of_an_observation_is_kept_in_one_time_zone(indexing: Any) -> None:
    corpus = indexing(FILES)
    observed, _ = corpus.observe(QUESTION, START, [indexing.answer()])
    in_rome = datetime(2026, 11, 15, 11, 0, 30, 999, timezone(timedelta(hours=1)))
    reading.keep_texts(corpus.archive.texts, observed)

    with corpus.archive.database.transaction() as connection:
        written = reading.write(
            connection, observed, created_at=in_rome, factai_version="0.1.0"
        )
        with pytest.raises(ValueError, match="time zone"):
            reading.write(
                connection,
                observed,
                created_at=datetime(2026, 11, 15, 11, 0),
                factai_version="0.1.0",
            )

    assert written.created_at == datetime(2026, 11, 15, 10, 0, 30, tzinfo=UTC)
    assert rows(corpus)[0][8] == "2026-11-15T10:00:30+00:00"


def test_observation_that_failed_is_recorded_with_what_was_sent(indexing: Any) -> None:
    corpus = indexing(FILES)
    observed, _ = corpus.observe(
        QUESTION, START, ["not json", ProviderError(ErrorKind.RATE_LIMIT)]
    )

    written = corpus.record(observed)
    with corpus.archive.database.reading() as connection:
        found = reading.load(connection, written.id)

    assert found == written
    assert [request.error for request in written.record.requests] == [
        None,
        ErrorKind.RATE_LIMIT,
    ]


def test_correction_that_was_not_sent_is_recorded_with_its_numbers(
    indexing: Any,
) -> None:
    """Read back, the record says again why the reply was not asked a second time."""
    corpus = indexing(FILES)
    planned = corpus.plan(QUESTION, START)
    context = planned.identity.budget.instructions + planned.total + 6000 + 10
    observed, _ = corpus.observe(
        QUESTION, START, ["not json"], settings=indexing.model(context)
    )

    written = corpus.record(observed)
    with corpus.archive.database.reading() as connection:
        found = reading.load(connection, written.id)

    assert observed.record.not_sent is not None
    assert found == written
    assert [
        row[2:6] for row in rows(corpus) if row[5] == "correction_does_not_fit"
    ] == [("response", None, None, "correction_does_not_fit")]


def test_same_observation_in_two_archives_leaves_the_same_rows_and_texts(
    indexing: Any, new_checkout: Any
) -> None:
    """Nothing of the machine or of the moment enters what is kept, but the date given."""
    kept = []
    for _ in range(2):
        checkout = new_checkout()
        corpus = type(indexing)(checkout)(FILES)
        observed, _ = corpus.observe(QUESTION, START, ["not json", indexing.answer()])
        corpus.record(observed)
        blobs = sorted(
            file.relative_to(checkout.data).parts[-2:]
            for file in checkout.data.rglob("*")
            if "blobs" in file.parts and file.is_file()
        )
        kept.append((rows(corpus), blobs))
        corpus.archive.close()

    assert kept[0] == kept[1]
    assert len(kept[0][0]) > 8


@pytest.mark.parametrize(
    "damage",
    [
        "UPDATE observations SET status = 'finished'",
        'UPDATE observations SET identity = \'{"question": "What?"}\'',
        "UPDATE record_steps SET outcome = 'skipped' WHERE outcome = 'read'",
        "UPDATE record_steps SET parts = '[[1]]' WHERE parts IS NOT NULL",
        "UPDATE record_steps SET provider = NULL WHERE parts IS NOT NULL",
        "UPDATE record_steps SET duration_ms = NULL WHERE parts IS NOT NULL",
        "UPDATE readings SET map = 'not json'",
        "UPDATE coverage SET outcome = 'seen'",
    ],
)
def test_record_the_archive_holds_damaged_is_refused_without_being_repeated(
    indexing: Any, damage: str
) -> None:
    corpus = indexing(FILES)
    observed, _ = corpus.observe(QUESTION, START, [indexing.answer()])
    written = corpus.record(observed)

    with corpus.archive.database.transaction() as connection:
        connection.execute(damage)
        with pytest.raises(RecordUnreadable) as refused:
            reading.load(connection, written.id)

    assert refused.value.observation == written.id
    assert refused.value.__cause__ is None


def test_text_that_is_not_the_one_the_record_names_is_not_kept_for_it(
    indexing: Any,
) -> None:
    corpus = indexing(FILES)
    observed, _ = corpus.observe(QUESTION, START, [indexing.answer()])
    fingerprint = next(iter(observed.texts))
    altered = replace(observed, texts={**observed.texts, fingerprint: "another text"})

    with pytest.raises(ValueError, match="not the one"):
        reading.keep_texts(corpus.archive.texts, altered)
