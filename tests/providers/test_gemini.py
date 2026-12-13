"""Tests of the adapter for Gemini, with its library sent to a service of this machine."""

import json
import threading
from pathlib import Path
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
from factai.providers.adapters.gemini import SERVICE, GeminiService

KEY = "AIza-test-7c1e9b3d5f"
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
JSON = {"Content-Type": "application/json"}


def ask(service: Any, request: CompletionRequest = REQUEST) -> Any:
    attempt = GeminiService("gemini-test", KEY, service=service.url)
    return attempt(request, 5, threading.Event())


def error_said(
    code: int, status: str, message: str, reason: str | None = None
) -> bytes:
    error: dict[str, object] = {"code": code, "message": message, "status": status}
    if reason is not None:
        error["details"] = [
            {"@type": "type.googleapis.com/google.rpc.ErrorInfo", "reason": reason}
        ]
    return json.dumps({"error": error}).encode()


def received_header(received: Any, name: str) -> str | None:
    return {key.lower(): value for key, value in received.headers.items()}.get(name)


def test_adapter_calls_the_service_of_the_gemini_interface() -> None:
    assert SERVICE == "https://generativelanguage.googleapis.com"


def test_request_carries_the_messages_the_limit_and_the_json_form(
    service: Any, replies: Any
) -> None:
    service.plan(replies.Step(body=replies.gemini_reply(), headers=JSON))

    ask(service)

    (received,) = service.received
    assert received.path == "/v1/models/gemini-test:generateContent"
    said = received.said
    assert set(said) == {"contents", "systemInstruction", "generationConfig"}
    assert said["contents"] == [
        {"role": "user", "parts": [{"text": "question"}]},
        {"role": "model", "parts": [{"text": "first reply"}]},
        {"role": "user", "parts": [{"text": "correction"}]},
    ]
    assert said["systemInstruction"]["parts"] == [{"text": "contract"}]
    assert said["generationConfig"] == {
        "maxOutputTokens": 321,
        "responseMimeType": "application/json",
    }


@pytest.mark.parametrize("temperature", [None, 0.0, 0.7])
def test_temperature_is_sent_only_when_the_request_has_one(
    service: Any, replies: Any, temperature: float | None
) -> None:
    """Without one the service samples at its own default, which Google advises for Gemini 3."""
    service.plan(replies.Step(body=replies.gemini_reply(), headers=JSON))

    ask(service, CompletionRequest(REQUEST.messages, 321, temperature=temperature))

    (received,) = service.received
    assert received.said["generationConfig"].get("temperature") == temperature


def test_key_goes_to_the_service_in_one_header_and_nowhere_else(
    service: Any, replies: Any
) -> None:
    service.plan(replies.Step(body=replies.gemini_reply(), headers=JSON))

    ask(service)

    (received,) = service.received
    carrying = [name for name, value in received.headers.items() if KEY in value]
    assert len(carrying) == 1
    assert KEY not in received.path
    assert KEY.encode() not in received.body


def test_variables_of_the_library_neither_move_the_request_nor_record_it(
    service: Any,
    other_service: Any,
    replies: Any,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
) -> None:
    """Read by the library when it is not given the choice: key, address, service, version,
    and a mode that writes every request and reply to files and prints on the terminal.
    """
    recorded = tmp_path / "replays"
    recorded.mkdir()
    for name, value in {
        "GOOGLE_API_KEY": "key-from-the-environment",
        "GEMINI_API_KEY": "another-key-from-the-environment",
        "GOOGLE_GEMINI_BASE_URL": other_service.url,
        "GOOGLE_VERTEX_BASE_URL": other_service.url,
        "GOOGLE_GENAI_USE_VERTEXAI": "true",
        "GOOGLE_GENAI_USE_ENTERPRISE": "true",
        "GOOGLE_CLOUD_PROJECT": "project",
        "GOOGLE_CLOUD_LOCATION": "location",
        "GOOGLE_GENAI_API_VERSION": "v1beta",
        "GOOGLE_GENAI_CLIENT_MODE": "record",
        "GOOGLE_GENAI_REPLAYS_DIRECTORY": str(recorded),
        "GOOGLE_GENAI_REPLAY_ID": "factai",
    }.items():
        monkeypatch.setenv(name, value)
    service.plan(replies.Step(body=replies.gemini_reply(), headers=JSON))

    ask(service)

    assert other_service.received == []
    (received,) = service.received
    assert received.path == "/v1/models/gemini-test:generateContent"
    assert received_header(received, "x-goog-api-key") == KEY
    assert list(recorded.rglob("*")) == []
    assert capfd.readouterr() == ("", "")


def test_redirect_is_refused_and_the_other_host_receives_nothing(
    service: Any, other_service: Any, replies: Any
) -> None:
    """Followed, the library would send the text and the key to the other host."""
    elsewhere = {"Location": f"{other_service.url}/v1/models/m:generateContent"}
    service.plan(replies.Step(status=307, headers=elsewhere))

    with pytest.raises(ProviderError) as failed:
        ask(service)

    assert (failed.value.kind, failed.value.status) == (ErrorKind.INVALID_REQUEST, 307)
    assert other_service.received == []


def test_reply_is_the_text_of_the_model_without_its_reasoning(
    service: Any, replies: Any
) -> None:
    usage = {
        "promptTokenCount": 1000,
        "candidatesTokenCount": 87,
        "thoughtsTokenCount": 400,
        "totalTokenCount": 1487,
    }
    service.plan(
        replies.Step(body=replies.gemini_reply("the answer", usage=usage), headers=JSON)
    )

    reply = ask(service)

    assert reply.text == "the answer"
    # The reasoning counts in the limit of the output, so it counts in its tokens.
    assert (reply.input_tokens, reply.output_tokens) == (1000, 487)


@pytest.mark.parametrize(
    ("said", "reason"),
    [
        ("STOP", FinishReason.STOP),
        ("MAX_TOKENS", FinishReason.OUTPUT_LIMIT),
        ("SAFETY", FinishReason.OTHER),
        ("RECITATION", FinishReason.OTHER),
        ("PROHIBITED_CONTENT", FinishReason.OTHER),
        pytest.param(
            "A_REASON_ADDED_LATER",
            FinishReason.OTHER,
            # The library warns of a value it does not know; factai runs with no warning.
            marks=pytest.mark.filterwarnings(
                "ignore:A_REASON_ADDED_LATER is not a valid FinishReason:UserWarning"
            ),
        ),
        (None, FinishReason.OTHER),
    ],
)
def test_reason_the_reply_ended_is_kept_as_said_and_as_factai_acts_on_it(
    service: Any, replies: Any, said: str | None, reason: FinishReason
) -> None:
    service.plan(
        replies.Step(body=replies.gemini_reply(finish_reason=said), headers=JSON)
    )

    reply = ask(service)

    assert (reply.finish_reason, reply.provider_finish_reason) == (reason, said)


def test_prompt_blocked_by_the_service_is_an_empty_reply_with_no_reason(
    service: Any, replies: Any
) -> None:
    """The service answers without a candidate: the reading finds nothing to read."""
    blocked = {
        "promptFeedback": {"blockReason": "SAFETY"},
        "usageMetadata": {"promptTokenCount": 12},
    }
    service.plan(replies.Step(body=json.dumps(blocked).encode(), headers=JSON))

    reply = ask(service)

    assert (reply.text, reply.finish_reason, reply.provider_finish_reason) == (
        "",
        FinishReason.OTHER,
        None,
    )
    assert (reply.input_tokens, reply.output_tokens) == (12, 0)


@pytest.mark.parametrize(
    ("status", "body", "kind"),
    [
        (
            400,
            error_said(
                400,
                "INVALID_ARGUMENT",
                "API key not valid. Please pass a valid API key.",
                "API_KEY_INVALID",
            ),
            ErrorKind.AUTH,
        ),
        (
            403,
            error_said(403, "PERMISSION_DENIED", "Permission denied."),
            ErrorKind.AUTH,
        ),
        (
            404,
            error_said(404, "NOT_FOUND", "models/gemini-test is not found."),
            ErrorKind.INVALID_REQUEST,
        ),
        (
            400,
            error_said(400, "INVALID_ARGUMENT", "Invalid value at 'generation_config'"),
            ErrorKind.INVALID_REQUEST,
        ),
        (
            400,
            error_said(
                400,
                "INVALID_ARGUMENT",
                "The input token count (151486) exceeds the maximum number of tokens"
                " allowed (131072).",
            ),
            ErrorKind.CONTEXT_OVERFLOW,
        ),
        (
            429,
            error_said(429, "RESOURCE_EXHAUSTED", "Quota exceeded."),
            ErrorKind.RATE_LIMIT,
        ),
        (500, error_said(500, "INTERNAL", "Internal error."), ErrorKind.TRANSIENT),
        (503, error_said(503, "UNAVAILABLE", "Overloaded."), ErrorKind.TRANSIENT),
        (503, b"", ErrorKind.TRANSIENT),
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
    said = error_said(400, "INVALID_ARGUMENT", "unexpected text QUESTION-MARKER-91c2")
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
        b'{"candidates": "text"}',
        b'{"candidates": [{"content": {"parts": [{"text": 7}]}}]}',
        (
            b'{"candidates": [{"content": {"parts": [{"text": "ok"}]}}],'
            b' "usageMetadata": {"promptTokenCount": "many"}}'
        ),
    ],
)
def test_answer_that_is_not_a_reply_is_a_failed_request(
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
    service.plan(replies.Step(body=replies.gemini_reply("a\ud800b"), headers=JSON))

    with pytest.raises(ProviderError) as failed:
        ask(service)

    assert failed.value.kind is ErrorKind.TRANSIENT


def test_service_silent_past_the_time_left_is_a_timeout(
    service: Any, replies: Any
) -> None:
    """The library gets the time that is left, and gives up when it is over."""
    service.plan(replies.Step(wait_s=5))
    attempt = GeminiService("gemini-test", KEY, service=service.url)

    with pytest.raises(ProviderError) as failed:
        attempt(REQUEST, 0.3, threading.Event())

    assert failed.value.kind is ErrorKind.TIMEOUT


def test_text_larger_than_the_limit_is_refused(service: Any, replies: Any) -> None:
    large = replies.gemini_reply("a" * 300 * 1024)
    service.plan(replies.Step(body=large, headers=JSON))

    with pytest.raises(ProviderError) as failed:
        ask(service)

    assert failed.value.kind is ErrorKind.RESPONSE_TOO_LARGE
