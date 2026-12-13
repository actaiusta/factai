"""Tests of the provider that gives replies written beforehand."""

import json

import pytest

from factai.providers import (
    CompletionRequest,
    CompletionResponse,
    ErrorKind,
    FinishReason,
    Message,
    ProviderError,
    Role,
    ScriptedProvider,
    ScriptEnded,
    scripted_from_json,
)


def request(text: str) -> CompletionRequest:
    return CompletionRequest((Message(Role.USER, text),), 100, 0)


def test_replies_come_in_the_order_of_the_script_and_requests_are_kept() -> None:
    first = CompletionResponse("one", FinishReason.STOP)
    cut = CompletionResponse("tw", FinishReason.OUTPUT_LIMIT, "length", 10, 2)
    provider = ScriptedProvider([first, ProviderError(ErrorKind.RATE_LIMIT), cut])

    assert provider.complete(request("a")) == first
    with pytest.raises(ProviderError) as failed:
        provider.complete(request("b"))
    assert failed.value.kind is ErrorKind.RATE_LIMIT
    assert provider.complete(request("c")) == cut
    assert provider.requests == (request("a"), request("b"), request("c"))


def test_reply_that_is_not_a_text_is_a_failed_request() -> None:
    provider = scripted_from_json('[{"text": "a\\ud800b"}]')

    with pytest.raises(ProviderError) as failed:
        provider.complete(request("a"))

    assert failed.value.kind is ErrorKind.TRANSIENT


def test_request_after_the_last_reply_is_an_error_of_the_script() -> None:
    """A test that asks more than it planned must not get a reply made up."""
    provider = ScriptedProvider([])

    with pytest.raises(ScriptEnded):
        provider.complete(request("a"))


def test_reply_larger_than_the_limit_is_refused_as_from_a_service() -> None:
    at_the_limit = CompletionResponse("a" * 256 * 1024, FinishReason.STOP)
    over = CompletionResponse("a" * 300 * 1024, FinishReason.STOP)
    provider = ScriptedProvider([at_the_limit, over])

    assert provider.complete(request("a")) == at_the_limit
    with pytest.raises(ProviderError) as failed:
        provider.complete(request("b"))
    assert failed.value.kind is ErrorKind.RESPONSE_TOO_LARGE


def test_script_in_a_file_gives_each_reply_its_reason_or_that_the_model_stopped() -> (
    None
):
    script = [
        {"text": "whole"},
        {
            "text": "cu",
            "finish_reason": "output_limit",
            "provider_finish_reason": "length",
        },
        {"text": "counted", "input_tokens": 1262, "output_tokens": 87},
        {"error": "context_overflow"},
    ]

    provider = scripted_from_json(json.dumps(script))

    assert provider.complete(request("a")) == CompletionResponse(
        "whole", FinishReason.STOP
    )
    assert provider.complete(request("b")) == CompletionResponse(
        "cu", FinishReason.OUTPUT_LIMIT, "length"
    )
    assert provider.complete(request("c")) == CompletionResponse(
        "counted", FinishReason.STOP, None, 1262, 87
    )
    with pytest.raises(ProviderError) as failed:
        provider.complete(request("d"))
    assert failed.value.kind is ErrorKind.CONTEXT_OVERFLOW


@pytest.mark.parametrize(
    "content",
    [
        "not json MARKER-77aa",
        '{"text": "MARKER-77aa"}',
        '[{"reply": "MARKER-77aa"}]',
        '[{"text": 7}]',
        '["MARKER-77aa"]',
        '[{"text": "MARKER-77aa", "finish_reason": "length"}]',
        '[{"text": "MARKER-77aa", "input_tokens": "12"}]',
        '[{"text": "MARKER-77aa", "output_tokens": true}]',
        '[{"error": "MARKER-77aa"}]',
    ],
)
def test_file_that_is_not_a_script_is_refused_without_repeating_it(
    content: str,
) -> None:
    with pytest.raises(ValueError, match="not a script") as refused:
        scripted_from_json(content)

    assert "MARKER" not in f"{refused.value!r} {refused.value.__cause__!r}"
    assert refused.value.__suppress_context__
