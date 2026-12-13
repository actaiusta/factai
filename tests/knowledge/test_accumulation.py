"""Tests of the accumulation: an observation and what its reply gives, written all or nothing."""

import json
from datetime import timedelta
from typing import Any

import pytest

from factai import findings, reading
from factai.providers import ErrorKind, ProviderError

APP = """class Session:
    def send(self, request):
        return self.adapter.send(request)

    def close(self):
        self.adapter.close()
"""
FILES = {"src/app.py": APP}
START = ["main:src/app.py"]
FACT = {
    "statement": "send() passes the request to the adapter.",
    "citations": [{"quote": "return self.adapter.send(request)"}],
}
TABLES = (
    "observations",
    "readings",
    "record_steps",
    "coverage",
    "claims",
    "unreadable",
    "findings",
    "finding_supports",
)


def rows(corpus: Any) -> dict[str, int]:
    with corpus.archive.database.reading() as connection:
        return {
            table: connection.execute(f"SELECT count(*) FROM {table}").fetchone()[0]  # noqa: S608
            for table in TABLES
        }


class Refused(Exception):
    pass


def test_observation_is_written_with_its_claims_and_findings_or_not_at_all(
    indexing: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A failure while the findings are written leaves no observation without them."""
    corpus = indexing(FILES)
    observed, _ = corpus.observe("What?", START, [indexing.answer(FACT)])

    def failing(*arguments: object, **named: object) -> None:
        raise Refused

    with monkeypatch.context() as patched:
        patched.setattr(findings, "write", failing)
        with pytest.raises(Refused):
            corpus.accumulate(observed)
    nothing = rows(corpus)
    observation, _ = corpus.accumulate(observed)

    assert set(nothing.values()) == {0}
    assert observation.run == 1
    assert rows(corpus) == {
        "observations": 1,
        "readings": 1,
        "record_steps": 2,
        "coverage": 4,
        "claims": 1,
        "unreadable": 0,
        "findings": 1,
        "finding_supports": 1,
    }


def test_finding_keeps_the_claim_it_was_first_written_from(indexing: Any) -> None:
    """In a reply, the first claim that produces it; then the first observation written."""
    corpus = indexing(FILES)
    again = {**FACT, "consequence": "Nothing to change."}
    observed, _ = corpus.observe(
        "What?", START, [indexing.answer({"statement": "x"}, FACT, again)]
    )
    first, anchored = corpus.accumulate(observed)
    corpus.moment += timedelta(days=1)
    later, _ = corpus.observe("Is it safe?", START, [indexing.answer(again)])
    second, _ = corpus.accumulate(later)

    (found,) = anchored.findings
    with corpus.archive.database.reading() as connection:
        kept = findings.finding(connection, found.id)

    assert found.claim == 2
    assert kept.claim == findings.claim_id(first.id, 2)
    assert [support.claim for support in kept.supports] == [
        findings.claim_id(first.id, 2),
        findings.claim_id(first.id, 3),
        findings.claim_id(second.id, 1),
    ]


def test_reply_cut_by_the_service_gives_only_the_claims_it_holds_whole(
    indexing: Any,
) -> None:
    from factai.providers import CompletionResponse, FinishReason

    corpus = indexing(FILES)
    whole = indexing.answer(FACT, {**FACT, "statement": "Second."})
    cut = whole[: whole.index("Second.")]
    observed, _ = corpus.observe(
        "What?", START, [CompletionResponse(cut, FinishReason.OUTPUT_LIMIT, "length")]
    )

    _, anchored = corpus.accumulate(observed)

    assert observed.cause is reading.Cause.TRUNCATED
    assert [claim.number for claim in anchored.claims] == [1]
    assert (anchored.unreadable, anchored.unreadable_reply) == ((), None)


def test_reply_that_could_not_be_read_and_a_correction_that_failed_give_no_claims(
    indexing: Any,
) -> None:
    """The model did not answer what it was asked last: its first reply stays in the record."""
    corpus = indexing(FILES)
    observed, _ = corpus.observe(
        "What?", START, ["not json", ProviderError(ErrorKind.TRANSIENT)]
    )

    observation, anchored = corpus.accumulate(observed)

    assert (observation.status, observation.cause) == (
        reading.Status.INTERRUPTED,
        reading.Cause.PROVIDER_ERROR,
    )
    assert anchored == findings.Anchored()
    first = observation.record.requests[0].response
    assert corpus.archive.texts.read(first) == "not json"
    assert rows(corpus)["unreadable"] == rows(corpus)["claims"] == 0


def test_reply_to_the_correction_is_the_one_anchored(indexing: Any) -> None:
    corpus = indexing(FILES)
    observed, _ = corpus.observe(
        "What?", START, [json.dumps({"claims": []}), indexing.answer(FACT)]
    )

    _, anchored = corpus.accumulate(observed)

    assert len(observed.record.requests) == 2
    assert [claim.state for claim in anchored.claims] == [findings.ClaimState.ANCHORED]


def test_reply_to_a_prompt_the_service_cut_gives_no_claims(indexing: Any) -> None:
    """The model answered on text it did not get: what it cites proves nothing."""
    from factai.providers import CompletionResponse, FinishReason

    corpus = indexing(FILES)
    planned = corpus.plan("What?", START)
    estimate = planned.identity.budget.instructions + planned.total
    cut = CompletionResponse(
        indexing.answer(FACT), FinishReason.STOP, "stop", (estimate - 1) // 2, 9
    )
    observed, _ = corpus.observe("What?", START, [cut])

    observation, anchored = corpus.accumulate(observed)

    assert observation.record.requests[0].response is not None
    assert anchored == findings.Anchored()
    assert rows(corpus)["findings"] == 0
