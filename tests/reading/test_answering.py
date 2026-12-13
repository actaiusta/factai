"""Tests of the requests to the model: when a reply is asked again, and how each case ends."""

from typing import Any

import pytest

from factai.findings import contract
from factai.providers import (
    CompletionResponse,
    ErrorKind,
    FinishReason,
    Message,
    ProviderError,
    Role,
)
from factai.reading import (
    Cause,
    CorrectionNotSent,
    PartKind,
    Source,
    Status,
    Term,
)
from factai.reading.estimate import tokens

FILES = {"src/app.py": "def send(request):\n    return request\n"}
START = ["main:src/app.py::send"]
QUESTION = "What does send() do?"
UNREADABLE = '{"answer": {"claim": []}}'
CORRECTION = (
    'Your previous reply could not be read: "answer" has no "claims" list.'
    " Reply again with one JSON object that follows this schema:\n" + contract.schema()
)


def reply(
    text: str,
    finish: FinishReason = FinishReason.STOP,
    input_tokens: int | None = None,
    output_tokens: int | None = None,
) -> CompletionResponse:
    return CompletionResponse(text, finish, finish.value, input_tokens, output_tokens)


def ended(observed: Any) -> tuple[Status, Cause | None]:
    return observed.status, observed.cause


def test_reply_that_follows_the_contract_ends_a_complete_observation(
    indexing: Any,
) -> None:
    corpus = indexing(FILES)

    observed, provider = corpus.observe(
        QUESTION, START, [reply(indexing.answer(), FinishReason.STOP, 812, 9)]
    )

    (request,) = observed.record.requests
    assert ended(observed) == (Status.COMPLETE, None)
    assert [(part.message, part.kind) for part in request.parts] == [
        ("system", PartKind.CONTRACT),
        ("system", PartKind.LENS),
        ("user", PartKind.INPUT),
        ("user", PartKind.READING),
    ]
    assert (
        request.provider,
        request.model,
        request.temperature,
        request.max_output_tokens,
        request.input_tokens,
        request.output_tokens,
        request.finish_reason,
        request.provider_finish_reason,
        request.error,
    ) == ("local", "test-model", "0", 6000, 812, 9, FinishReason.STOP, "stop", None)
    assert request.estimated_tokens == (
        observed.identity.budget.instructions + observed.record.steps[0].size
    )
    assert (request.duration_ms, provider.requests[0].temperature) == (250, 0.0)
    assert observed.texts[request.response] == indexing.answer()


def test_reply_that_cannot_be_read_is_sent_back_with_what_is_wrong_and_the_schema(
    indexing: Any,
) -> None:
    corpus = indexing(FILES)

    observed, provider = corpus.observe(
        QUESTION, START, [UNREADABLE, indexing.answer()]
    )

    first, second = provider.requests
    assert second.messages == (
        *first.messages,
        Message(Role.ASSISTANT, UNREADABLE),
        Message(Role.USER, CORRECTION),
    )
    asked, asked_again = observed.record.requests
    assert [
        (part.message, part.kind) for part in asked_again.parts[len(asked.parts) :]
    ] == [
        ("assistant", PartKind.REPLY),
        ("user", PartKind.CORRECTION),
    ]
    assert asked_again.estimated_tokens == (
        asked.estimated_tokens + tokens(UNREADABLE) + tokens(CORRECTION)
    )
    assert ended(observed) == (Status.COMPLETE, None)
    assert CORRECTION in observed.texts.values()
    assert observed.record.not_sent is None


def test_reply_that_is_not_json_is_sent_back_with_how_to_write_a_string(
    indexing: Any,
) -> None:
    corpus = indexing(FILES)
    not_json = '{"answer": {"claims": [{"statement": "send says "hi""}]}}'

    _, provider = corpus.observe(QUESTION, START, [not_json, indexing.answer()])

    assert provider.requests[1].messages[-1] == Message(
        Role.USER,
        "Your previous reply could not be read: the reply is not valid JSON; in a"
        ' string, write a double quote as \\" and a line break as \\n. Reply again'
        " with one JSON object that follows this schema:\n" + contract.schema(),
    )


@pytest.mark.parametrize(
    ("replies", "requests", "status", "cause"),
    [
        # Cut by the service: asked again with the same limit it would be cut again.
        ([("{", FinishReason.OUTPUT_LIMIT)], 1, Status.DEGRADED, Cause.TRUNCATED),
        ([("{", FinishReason.CONTEXT_LIMIT)], 1, Status.DEGRADED, Cause.TRUNCATED),
        # No limit said: the text may just be badly written.
        (
            [("{", FinishReason.OTHER), ("{", FinishReason.STOP)],
            2,
            Status.DEGRADED,
            Cause.MALFORMED_RESPONSE,
        ),
        # The reply to the correction is a reply like the first: cut, it is not malformed.
        (
            [("{", FinishReason.STOP), ("{", FinishReason.OUTPUT_LIMIT)],
            2,
            Status.DEGRADED,
            Cause.TRUNCATED,
        ),
        # A reply that reads is whole, whatever the service says of its end.
        ([("READABLE", FinishReason.OUTPUT_LIMIT)], 1, Status.COMPLETE, None),
        (
            [("{", FinishReason.STOP), ("READABLE", FinishReason.OTHER)],
            2,
            Status.COMPLETE,
            None,
        ),
    ],
)
def test_how_an_observation_ends_follows_from_the_replies_and_from_why_each_stopped(
    indexing: Any,
    replies: list[tuple[str, FinishReason]],
    requests: int,
    status: Status,
    cause: Cause | None,
) -> None:
    corpus = indexing(FILES)
    script = [
        reply(text.replace("READABLE", indexing.answer()), finish)
        for text, finish in replies
    ]

    observed, provider = corpus.observe(QUESTION, START, [*script, indexing.answer()])

    assert (len(provider.requests), ended(observed)) == (requests, (status, cause))


@pytest.mark.parametrize(
    "kind",
    [
        ErrorKind.RATE_LIMIT,
        ErrorKind.TRANSIENT,
        ErrorKind.CONTEXT_OVERFLOW,
        ErrorKind.TIMEOUT,
        ErrorKind.RESPONSE_TOO_LARGE,
    ],
)
@pytest.mark.parametrize("before", [[], [UNREADABLE]])
def test_provider_that_fails_at_any_request_leaves_an_interrupted_observation(
    indexing: Any, kind: ErrorKind, before: list[str]
) -> None:
    corpus = indexing(FILES)

    observed, _ = corpus.observe(QUESTION, START, [*before, ProviderError(kind)])

    failed = observed.record.requests[-1]
    assert ended(observed) == (Status.INTERRUPTED, Cause.PROVIDER_ERROR)
    assert len(observed.record.requests) == len(before) + 1
    assert (failed.error, failed.response, failed.finish_reason) == (kind, None, None)
    # What was received before the failure is kept all the same.
    assert [observed.texts[one.response] for one in observed.record.requests[:-1]] == (
        before
    )


def test_correction_that_would_not_fit_the_context_is_not_sent_and_the_record_says_why(
    indexing: Any,
) -> None:
    corpus = indexing(FILES)
    planned = corpus.plan(QUESTION, START)
    estimate = planned.identity.budget.instructions + planned.total
    needed = estimate + tokens(UNREADABLE) + tokens(CORRECTION) + 6000
    script = [UNREADABLE, indexing.answer()]

    fits, fitting = corpus.observe(
        QUESTION, START, script, settings=indexing.model(needed)
    )
    does_not, refusing = corpus.observe(
        QUESTION, START, script, settings=indexing.model(needed - 1)
    )

    assert (len(fitting.requests), ended(fits)) == (2, (Status.COMPLETE, None))
    assert len(refusing.requests) == 1
    assert ended(does_not) == (Status.DEGRADED, Cause.MALFORMED_RESPONSE)
    assert does_not.record.not_sent == CorrectionNotSent(
        (
            Term("input", estimate, Source.ESTIMATE),
            Term("output", tokens(UNREADABLE), Source.ESTIMATE),
            Term("correction", tokens(CORRECTION), Source.ESTIMATE),
            Term("output_reserve", 6000, Source.SETTINGS),
        ),
        "correction_does_not_fit",
    )


def test_whether_a_correction_fits_is_counted_with_the_numbers_of_the_provider_when_it_gives_them(
    indexing: Any,
) -> None:
    """The estimate says it fits; the provider counted more tokens, and it does not."""
    corpus = indexing(FILES)
    planned = corpus.plan(QUESTION, START)
    estimate = planned.identity.budget.instructions + planned.total
    context = estimate + tokens(UNREADABLE) + tokens(CORRECTION) + 6000
    counted = reply(UNREADABLE, FinishReason.STOP, estimate + 40, 30)

    observed, provider = corpus.observe(
        QUESTION, START, [counted, indexing.answer()], settings=indexing.model(context)
    )

    assert len(provider.requests) == 1
    assert observed.record.not_sent is not None
    assert observed.record.not_sent.terms[:2] == (
        Term("input", estimate + 40, Source.PROVIDER),
        Term("output", 30, Source.PROVIDER),
    )
