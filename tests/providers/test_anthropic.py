"""Tests of the adapter for Anthropic, with its library sent to a service of this machine."""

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
from factai.providers.adapters.anthropic import SERVICE, AnthropicService

KEY = "sk-ant-test-5b7e2f0a4c"
REQUEST = CompletionRequest(
    messages=(
        Message(Role.SYSTEM, "contract"),
        Message(Role.USER, "question"),
        Message(Role.ASSISTANT, "first reply"),
        Message(Role.USER, "correction"),
    ),
    max_output_tokens=321,
    temperature=None,
    json_reply=True,
)


def ask(service: Any, request: CompletionRequest = REQUEST) -> Any:
    attempt = AnthropicService("claude-test", KEY, service=service.url)
    return attempt(request, 5, threading.Event())


def error_said(message: str, kind: str = "invalid_request_error") -> bytes:
    return json.dumps(
        {"type": "error", "error": {"type": kind, "message": message}}
    ).encode()


def test_adapter_calls_the_service_of_the_provider() -> None:
    assert SERVICE == "https://api.anthropic.com"


def test_request_carries_the_messages_and_the_limit_and_no_temperature(
    service: Any, replies: Any
) -> None:
    """The service refuses a request that carries a temperature, even the default one."""
    service.plan(replies.Step(body=replies.anthropic_message()))

    ask(service)

    (received,) = service.received
    assert received.path == "/v1/messages"
    assert received.said == {
        "model": "claude-test",
        "max_tokens": 321,
        "system": "contract",
        "messages": [
            {"role": "user", "content": "question"},
            {"role": "assistant", "content": "first reply"},
            {"role": "user", "content": "correction"},
        ],
    }


@pytest.mark.parametrize("temperature", [0.2, 0.0, 1.0])
def test_request_with_a_temperature_is_refused_before_it_is_sent(
    service: Any, temperature: float
) -> None:
    """Even the default value: the service would answer with an error all the same."""
    warm = CompletionRequest(REQUEST.messages, 321, temperature=temperature)

    with pytest.raises(ProviderError) as failed:
        ask(service, warm)

    assert failed.value.kind is ErrorKind.INVALID_REQUEST
    assert service.received == []


def test_key_goes_to_the_service_in_one_header_and_nowhere_else(
    service: Any, replies: Any
) -> None:
    service.plan(replies.Step(body=replies.anthropic_message()))

    ask(service)

    (received,) = service.received
    carrying = [name for name, value in received.headers.items() if KEY in value]
    assert len(carrying) == 1
    assert KEY.encode() not in received.body


def test_address_in_the_environment_does_not_move_the_request(
    service: Any, other_service: Any, replies: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The library reads these variables when it is given no address and no key."""
    monkeypatch.setenv("ANTHROPIC_BASE_URL", other_service.url)
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "token-from-the-environment")
    service.plan(replies.Step(body=replies.anthropic_message()))

    ask(service)

    assert other_service.received == []
    assert "token-from-the-environment" not in str(service.received[0].headers)


def test_reply_is_the_text_of_the_model_without_its_reasoning(
    service: Any, replies: Any
) -> None:
    usage = {
        "input_tokens": 1000,
        "cache_creation_input_tokens": 200,
        "cache_read_input_tokens": 62,
        "output_tokens": 87,
    }
    service.plan(
        replies.Step(body=replies.anthropic_message("the answer", usage=usage))
    )

    reply = ask(service)

    assert reply.text == "the answer"
    # The prompt is counted whole, whatever part of it the service had kept.
    assert (reply.input_tokens, reply.output_tokens) == (1262, 87)


@pytest.mark.parametrize(
    ("said", "reason"),
    [
        ("end_turn", FinishReason.STOP),
        ("stop_sequence", FinishReason.STOP),
        ("max_tokens", FinishReason.OUTPUT_LIMIT),
        ("model_context_window_exceeded", FinishReason.CONTEXT_LIMIT),
        ("refusal", FinishReason.OTHER),
        ("tool_use", FinishReason.OTHER),
        ("pause_turn", FinishReason.OTHER),
        ("a_reason_added_later", FinishReason.OTHER),
        (None, FinishReason.OTHER),
    ],
)
def test_reason_the_reply_ended_is_kept_as_said_and_as_factai_acts_on_it(
    service: Any, replies: Any, said: str | None, reason: FinishReason
) -> None:
    service.plan(replies.Step(body=replies.anthropic_message(stop_reason=said)))

    reply = ask(service)

    assert (reply.finish_reason, reply.provider_finish_reason) == (reason, said)


@pytest.mark.parametrize(
    ("status", "body", "kind"),
    [
        (401, error_said("invalid x-api-key", "authentication_error"), ErrorKind.AUTH),
        (403, error_said("not allowed", "permission_error"), ErrorKind.AUTH),
        (
            404,
            error_said("model: claude-test", "not_found_error"),
            ErrorKind.INVALID_REQUEST,
        ),
        (400, error_said("temperature: not supported"), ErrorKind.INVALID_REQUEST),
        (
            400,
            error_said("prompt is too long: 215000 tokens > 200000 maximum"),
            ErrorKind.CONTEXT_OVERFLOW,
        ),
        (
            400,
            error_said(
                "input length and `max_tokens` exceed context limit: 198280 + 21333"
                " > 200000, decrease input length or `max_tokens` and try again"
            ),
            ErrorKind.CONTEXT_OVERFLOW,
        ),
        (429, error_said("rate limited", "rate_limit_error"), ErrorKind.RATE_LIMIT),
        (500, error_said("internal", "api_error"), ErrorKind.TRANSIENT),
        (529, error_said("overloaded", "overloaded_error"), ErrorKind.TRANSIENT),
    ],
)
def test_refusal_of_the_service_is_the_kind_of_error_its_status_says(
    service: Any, replies: Any, status: int, body: bytes, kind: ErrorKind
) -> None:
    """One request each: the library makes no attempt of its own."""
    headers = {"Content-Type": "application/json", "Retry-After": "7"}
    service.plan(replies.Step(status=status, body=body, headers=headers))

    with pytest.raises(ProviderError) as failed:
        ask(service)

    assert (failed.value.kind, failed.value.status) == (kind, status)
    assert failed.value.retry_after_s == 7
    assert len(service.received) == 1


def test_error_carries_no_text_of_the_service_and_no_key(
    service: Any, replies: Any
) -> None:
    said = error_said("messages: unexpected text QUESTION-MARKER-91c2")
    service.plan(replies.Step(status=400, body=said))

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
        b'{"content": "text", "usage": {}}',
        b'{"content": [{"type": "text", "text": 7}], "usage": {}}',
        b'{"content": [{"type": "text", "text": "ok"}]}',
    ],
)
def test_answer_that_is_not_a_message_is_a_failed_request(
    service: Any, replies: Any, body: bytes
) -> None:
    headers = {"Content-Type": "application/json"}
    service.plan(replies.Step(body=body, headers=headers))

    with pytest.raises(ProviderError) as failed:
        ask(service)

    assert failed.value.kind is ErrorKind.TRANSIENT


def test_reply_that_is_not_a_text_is_a_failed_request(
    service: Any, replies: Any
) -> None:
    """Half of a surrogate pair cannot be written: kept, it would stop factai later."""
    service.plan(replies.Step(body=replies.anthropic_message("a\ud800b")))

    with pytest.raises(ProviderError) as failed:
        ask(service)

    assert failed.value.kind is ErrorKind.TRANSIENT


def test_text_larger_than_the_limit_is_refused(service: Any, replies: Any) -> None:
    large = replies.anthropic_message("a" * 300 * 1024)
    service.plan(replies.Step(body=large, headers={"Content-Type": "application/json"}))

    with pytest.raises(ProviderError) as failed:
        ask(service)

    assert failed.value.kind is ErrorKind.RESPONSE_TOO_LARGE
