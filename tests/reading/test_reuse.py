"""Tests of the reuse: the same question on the same text is answered from the archive."""

from typing import Any

import pytest

from factai.providers import ErrorKind, ProviderError
from factai.reading import Cause, Status, reusable
from factai.store.tables import validity as validity_tables
from factai.store.tables.validity import StoredValidity

FILES = {
    "src/app.py": "def send(request):\n    return request\n",
    "uv.lock": "version = 1\n",
}
START = ["main:src/app.py"]
QUESTION = "What does send() do?"


def found(corpus: Any, planned: Any) -> Any:
    return reusable(corpus.archive, planned.identity, corpus.state, corpus.reader)


def test_question_already_answered_on_this_text_is_found_with_its_latest_run(
    indexing: Any,
) -> None:
    corpus = indexing(FILES)
    planned = corpus.plan(QUESTION, START)
    before = found(corpus, planned)
    observed, _ = corpus.observe(QUESTION, START, [indexing.answer()])

    first = corpus.record(observed)
    after_one = found(corpus, planned)
    second = corpus.record(observed)
    after_two = found(corpus, planned)

    assert (before, after_one, after_two) == (None, first, second)
    assert (second.run, after_two.record) == (2, observed.record)


def test_another_question_model_or_text_is_not_answered_by_what_is_kept(
    indexing: Any,
) -> None:
    corpus = indexing(FILES)
    observed, _ = corpus.observe(QUESTION, START, [indexing.answer()])
    corpus.record(observed)

    others = [
        corpus.plan("What does send() return?", START),
        corpus.plan(QUESTION, START, settings=indexing.model(context_tokens=16384)),
    ]
    corpus.checkout.write("src/app.py", "def send(request):\n    return None\n")
    changed = indexing()

    assert [found(corpus, planned) for planned in others] == [None, None]
    assert found(changed, changed.plan(QUESTION, START)) is None


@pytest.mark.parametrize(
    ("start", "replies", "context", "ended", "reused"),
    [
        (START, ["not json", "still not"], 32768, Cause.MALFORMED_RESPONSE, True),
        (["main:uv.lock"], [], 32768, Cause.NOTHING_TO_READ, True),
        # Two tokens over the instructions and the reserve of the output: a budget of 1.
        (START, [], 7061, Cause.BUDGET, True),
        # No reply came: shown again, it would repeat the failure of the provider.
        (START, [ProviderError(ErrorKind.TIMEOUT)], 32768, Cause.PROVIDER_ERROR, False),
    ],
)
def test_observation_that_is_not_complete_is_reused_unless_the_model_gave_no_reply(
    indexing: Any,
    start: list[str],
    replies: list[Any],
    context: int,
    ended: Cause,
    reused: bool,
) -> None:
    corpus = indexing(FILES)
    settings = indexing.model(context)
    observed, _ = corpus.observe(QUESTION, start, replies, settings=settings)
    written = corpus.record(observed)

    again = found(corpus, corpus.plan(QUESTION, start, settings=settings))

    assert observed.cause is ended
    assert again == (written if reused else None)


def test_run_that_no_longer_holds_is_passed_over_for_the_latest_that_does(
    indexing: Any,
) -> None:
    """The same commit, read differently since the latest run was made."""
    corpus = indexing(FILES)
    planned = corpus.plan(QUESTION, START)
    observed, _ = corpus.observe(QUESTION, START, [indexing.answer()])
    first, second = corpus.record(observed), corpus.record(observed)
    decayed = '[[1,"main:src/app.py",["factai_upgrade"]]]'

    with corpus.archive.database.transaction() as connection:
        validity_tables.write_validity(
            connection, StoredValidity(second.id, corpus.state.id, False, decayed)
        )
    with_the_first = found(corpus, planned)
    with corpus.archive.database.transaction() as connection:
        validity_tables.write_validity(
            connection, StoredValidity(first.id, corpus.state.id, False, decayed)
        )
    with_none = found(corpus, planned)
    # A new run takes the next number all the same: no identifier is used twice.
    third = corpus.record(observed)

    assert (with_the_first, with_none) == (first, None)
    assert (third.run, third.status) == (3, Status.COMPLETE)
