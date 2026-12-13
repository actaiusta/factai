"""Tests of the adapter for OpenAI, with its library sent to a service of this machine."""

import json
import threading
from typing import Any

import pytest

from factai.providers import (
    CompletionRequest,
    ErrorKind,
    FinishReason,
    Message,
    ProviderError,
    Role,
)
from factai.providers.adapters.openai import SERVICE, OpenAIService

KEY = "sk-test-8c1d3e5f7a"
REQUEST = CompletionRequest(
    messages=(
        Message(Role.SYSTEM, "contract"),
        Message(Role.USER, "question"),
        Message(Role.ASSISTANT, "first reply"),
        Message(Role.USER, "correction"),
    ),
    max_output_tokens=321,
    temperature=0.25,
)
JSON = {"Content-Type": "application/json"}


def ask(service: Any, request: CompletionRequest = REQUEST) -> Any:
    attempt = OpenAIService("gpt-test", KEY, service=f"{service.url}/v1")
    return attempt(request, 5, threading.Event())


def error_said(message: str, code: str | None = None) -> bytes:
    error = {"message": message, "type": "invalid_request_error", "code": code}
    return json.dumps({"error": error}).encode()


def test_adapter_calls_the_service_of_the_provider() -> None:
    assert SERVICE == "https://api.openai.com/v1"


def test_request_carries_the_messages_and_the_limits_and_nothing_else(
    service: Any, replies: Any
) -> None:
    service.plan(replies.Step(body=replies.chat_completion(), headers=JSON))

    ask(service)

    (received,) = service.received
    assert received.path == "/v1/chat/completions"
    assert received.said == {
        "model": "gpt-test",
        "messages": [
            {"role": "system", "content": "contract"},
            {"role": "user", "content": "question"},
            {"role": "assistant", "content": "first reply"},
            {"role": "user", "content": "correction"},
        ],
        "max_completion_tokens": 321,
        "temperature": 0.25,
    }


def test_request_without_a_temperature_leaves_the_sampling_to_the_service(
    service: Any, replies: Any
) -> None:
    service.plan(replies.Step(body=replies.chat_completion(), headers=JSON))

    ask(service, CompletionRequest(REQUEST.messages, 321, temperature=None))

    (received,) = service.received
    assert "temperature" not in received.said


def test_request_for_a_json_reply_uses_the_json_mode_of_the_provider(
    service: Any, replies: Any
) -> None:
    service.plan(replies.Step(body=replies.chat_completion(), headers=JSON))
    asked = CompletionRequest(REQUEST.messages, 321, 0.25, json_reply=True)

    ask(service, asked)

    assert service.received[0].said["response_format"] == {"type": "json_object"}


def test_key_goes_to_the_service_in_one_header_and_nowhere_else(
    service: Any, replies: Any
) -> None:
    service.plan(replies.Step(body=replies.chat_completion(), headers=JSON))

    ask(service)

    (received,) = service.received
    carrying = [name for name, value in received.headers.items() if KEY in value]
    assert [name.lower() for name in carrying] == ["authorization"]
    assert KEY.encode() not in received.body


def test_address_in_the_environment_does_not_move_the_request(
    service: Any, other_service: Any, replies: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The library reads this variable when it is given no address."""
    monkeypatch.setenv("OPENAI_BASE_URL", f"{other_service.url}/v1")
    service.plan(replies.Step(body=replies.chat_completion(), headers=JSON))

    ask(service)

    assert other_service.received == []
    assert len(service.received) == 1


def test_reply_gives_the_text_and_the_counts_of_the_service(
    service: Any, replies: Any
) -> None:
    usage = {"prompt_tokens": 1262, "completion_tokens": 87, "total_tokens": 1349}
    body = replies.chat_completion("the answer", usage=usage)
    service.plan(replies.Step(body=body, headers=JSON))

    reply = ask(service)

    assert (reply.text, reply.input_tokens, reply.output_tokens) == (
        "the answer",
        1262,
        87,
    )


def test_reply_without_text_or_counts_is_an_empty_text_without_counts(
    service: Any, replies: Any
) -> None:
    service.plan(replies.Step(body=replies.chat_completion(text=None), headers=JSON))

    reply = ask(service)

    assert (reply.text, reply.input_tokens, reply.output_tokens) == ("", None, None)


@pytest.mark.parametrize(
    ("said", "reason"),
    [
        ("stop", FinishReason.STOP),
        ("length", FinishReason.OUTPUT_LIMIT),
        ("content_filter", FinishReason.OTHER),
        ("tool_calls", FinishReason.OTHER),
        (None, FinishReason.OTHER),
    ],
)
def test_reason_the_reply_ended_is_kept_as_said_and_as_factai_acts_on_it(
    service: Any, replies: Any, said: str | None, reason: FinishReason
) -> None:
    body = replies.chat_completion(finish_reason=said)
    service.plan(replies.Step(body=body, headers=JSON))

    reply = ask(service)

    assert (reply.finish_reason, reply.provider_finish_reason) == (reason, said)


@pytest.mark.parametrize(
    ("status", "body", "kind"),
    [
        (
            401,
            error_said("Incorrect API key provided", "invalid_api_key"),
            ErrorKind.AUTH,
        ),
        (403, error_said("Country not supported"), ErrorKind.AUTH),
        (
            404,
            error_said("The model does not exist", "model_not_found"),
            ErrorKind.INVALID_REQUEST,
        ),
        (400, error_said("Unsupported value: temperature"), ErrorKind.INVALID_REQUEST),
        (
            400,
            error_said("Please reduce the length.", "context_length_exceeded"),
            ErrorKind.CONTEXT_OVERFLOW,
        ),
        (
            429,
            error_said("Rate limit reached", "rate_limit_exceeded"),
            ErrorKind.RATE_LIMIT,
        ),
        (500, error_said("The server had an error"), ErrorKind.TRANSIENT),
        (503, error_said("Overloaded"), ErrorKind.TRANSIENT),
    ],
)
def test_refusal_of_the_service_is_the_kind_of_error_its_status_says(
    service: Any, replies: Any, status: int, body: bytes, kind: ErrorKind
) -> None:
    """One request each: the library makes no attempt of its own."""
    headers = {**JSON, "Retry-After": "7"}
    service.plan(replies.Step(status=status, body=body, headers=headers))

    with pytest.raises(ProviderError) as failed:
        ask(service)

    assert (failed.value.kind, failed.value.status) == (kind, status)
    assert failed.value.retry_after_s == 7
    assert len(service.received) == 1


def test_error_carries_no_text_of_the_service_and_no_key(
    service: Any, replies: Any
) -> None:
    said = error_said("Invalid text: QUESTION-MARKER-91c2")
    service.plan(replies.Step(status=400, body=said, headers=JSON))

    with pytest.raises(ProviderError) as failed:
        ask(service)

    shown = f"{failed.value!r} {failed.value} {failed.value.__cause__!r}"
    assert "MARKER" not in shown
    assert KEY not in shown
    assert failed.value.__suppress_context__


@pytest.mark.parametrize(
    "body",
    [
        b"<html>gateway</html>",
        b"{}",
        b'{"choices": []}',
        b'{"choices": [{"message": {"content": 7}}]}',
        b'{"choices": [{"finish_reason": "stop"}]}',
    ],
)
def test_answer_that_is_not_a_completion_is_a_failed_request(
    service: Any, replies: Any, body: bytes
) -> None:
    service.plan(replies.Step(body=body, headers=JSON))

    with pytest.raises(ProviderError) as failed:
        ask(service)

    assert failed.value.kind is ErrorKind.TRANSIENT


def test_reply_that_is_not_a_text_is_a_failed_request(
    service: Any, replies: Any
) -> None:
    """Half of a surrogate pair cannot be written: kept, it would stop factai later."""
    service.plan(replies.Step(body=replies.chat_completion("a\ud800b"), headers=JSON))

    with pytest.raises(ProviderError) as failed:
        ask(service)

    assert failed.value.kind is ErrorKind.TRANSIENT


def test_text_larger_than_the_limit_is_refused(service: Any, replies: Any) -> None:
    large = replies.chat_completion("a" * 300 * 1024)
    service.plan(replies.Step(body=large, headers=JSON))

    with pytest.raises(ProviderError) as failed:
        ask(service)

    assert failed.value.kind is ErrorKind.RESPONSE_TOO_LARGE
