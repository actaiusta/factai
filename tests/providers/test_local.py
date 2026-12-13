"""Tests of the adapter for a service that the user chose, on a service of this machine."""

import json
import socket
from typing import Any

import pytest

from factai.config import ModelSettings
from factai.config import Provider as ServiceName
from factai.config.address import service_address
from factai.providers import (
    MAX_REPLY_BYTES,
    CompletionRequest,
    ErrorKind,
    FinishReason,
    Message,
    ProviderError,
    Role,
    provider_for,
)

KEY = "sk-local-0d6f3b1c9a"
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


LLAMA_CPP_OVERFLOW = (
    b'{"error":{"code":400,"message":"the request exceeds the available'
    b' context size, try increasing it","type":"exceed_context_size_error"}}'
)
VLLM_OVERFLOW = (
    b'{"error":{"message":"This model\'s maximum context length is 4096'
    b' tokens.","code":"context_length_exceeded"}}'
)


def settings(
    url: str, key_env: str | None = None, timeout_s: int = 600
) -> ModelSettings:
    return ModelSettings(
        provider=ServiceName.LOCAL,
        name="qwen2.5-coder:7b",
        context_tokens=32768,
        max_output_tokens=None,
        temperature=0.25,
        key_env=key_env,
        address=service_address(f"{url}/v1"),
        timeout_s=timeout_s,
    )


def no_waits(seconds: float) -> None:
    """New attempts follow at once: the waits are tested with the attempts."""


def ask(service: Any, request: CompletionRequest = REQUEST) -> Any:
    provider = provider_for(settings(service.url), {}, sleep=no_waits)
    return provider.complete(request)


def kind_of_failure(service: Any) -> ErrorKind:
    with pytest.raises(ProviderError) as failed:
        ask(service)
    return failed.value.kind


def test_request_carries_the_messages_and_the_limits_and_nothing_else(
    service: Any, replies: Any
) -> None:
    service.plan(replies.Step(body=replies.chat_completion()))

    ask(service)

    (received,) = service.received
    assert received.path == "/v1/chat/completions"
    assert received.said == {
        "model": "qwen2.5-coder:7b",
        "messages": [
            {"role": "system", "content": "contract"},
            {"role": "user", "content": "question"},
            {"role": "assistant", "content": "first reply"},
            {"role": "user", "content": "correction"},
        ],
        "max_tokens": 321,
        "temperature": 0.25,
        "stream": False,
    }
    assert "Authorization" not in received.headers


def test_request_without_a_temperature_leaves_the_sampling_to_the_service(
    service: Any, replies: Any
) -> None:
    service.plan(replies.Step(body=replies.chat_completion()))

    ask(service, CompletionRequest(REQUEST.messages, 321, temperature=None))

    (received,) = service.received
    assert "temperature" not in received.said


def test_request_for_a_json_reply_uses_the_json_mode_of_the_interface(
    service: Any, replies: Any
) -> None:
    service.plan(replies.Step(body=replies.chat_completion()))
    asked = CompletionRequest(REQUEST.messages, 321, 0.25, json_reply=True)

    ask(service, asked)

    assert service.received[0].said["response_format"] == {"type": "json_object"}


def test_key_is_sent_only_when_the_user_names_its_variable(
    service: Any, replies: Any
) -> None:
    service.plan(replies.Step(body=replies.chat_completion()))
    environment = {"LOCAL_MODEL_KEY": KEY, "OPENAI_API_KEY": "sk-not-this-one"}

    provider_for(settings(service.url, "LOCAL_MODEL_KEY"), environment).complete(
        REQUEST
    )
    provider_for(settings(service.url), environment).complete(REQUEST)

    with_key, without_key = service.received
    assert with_key.headers["Authorization"] == f"Bearer {KEY}"
    assert "Authorization" not in without_key.headers


def test_reply_gives_the_text_and_the_counts_of_the_service(
    service: Any, replies: Any
) -> None:
    usage = {"prompt_tokens": 1262, "completion_tokens": 87, "total_tokens": 1349}
    service.plan(replies.Step(body=replies.chat_completion("the answer", usage=usage)))

    reply = ask(service)

    assert (reply.text, reply.input_tokens, reply.output_tokens) == (
        "the answer",
        1262,
        87,
    )


@pytest.mark.parametrize(
    "usage",
    [None, {}, {"prompt_tokens": "12"}, {"prompt_tokens": True}, {"prompt_tokens": -1}],
)
def test_count_the_service_does_not_give_as_a_number_is_not_made_up(
    service: Any, replies: Any, usage: dict[str, object] | None
) -> None:
    service.plan(replies.Step(body=replies.chat_completion(usage=usage)))

    reply = ask(service)

    assert (reply.input_tokens, reply.output_tokens) == (None, None)


@pytest.mark.parametrize(
    ("said", "reason"),
    [
        ("stop", FinishReason.STOP),
        ("length", FinishReason.OUTPUT_LIMIT),
        ("content_filter", FinishReason.OTHER),
        ("tool_calls", FinishReason.OTHER),
        ("STOP", FinishReason.OTHER),
        (None, FinishReason.OTHER),
    ],
)
def test_reason_the_reply_ended_is_kept_as_said_and_as_factai_acts_on_it(
    service: Any, replies: Any, said: str | None, reason: FinishReason
) -> None:
    """Only a limit the service declares is a cut: an unknown reason is not one."""
    service.plan(replies.Step(body=replies.chat_completion(finish_reason=said)))

    reply = ask(service)

    assert (reply.finish_reason, reply.provider_finish_reason) == (reason, said)


def test_reply_without_text_is_an_empty_text(service: Any, replies: Any) -> None:
    service.plan(replies.Step(body=replies.chat_completion(text=None)))

    assert ask(service).text == ""


@pytest.mark.parametrize(
    ("status", "body", "kind"),
    [
        (401, b"{}", ErrorKind.AUTH),
        (403, b"forbidden", ErrorKind.AUTH),
        (404, b'{"error": "model not found"}', ErrorKind.INVALID_REQUEST),
        (400, b'{"error": "bad parameter"}', ErrorKind.INVALID_REQUEST),
        (
            400,
            LLAMA_CPP_OVERFLOW,
            ErrorKind.CONTEXT_OVERFLOW,
        ),
        (
            400,
            VLLM_OVERFLOW,
            ErrorKind.CONTEXT_OVERFLOW,
        ),
        (429, b"slow down", ErrorKind.RATE_LIMIT),
        (500, b"exceeds the available context size", ErrorKind.TRANSIENT),
        (503, b"", ErrorKind.TRANSIENT),
    ],
)
def test_refusal_of_the_service_is_the_kind_of_error_its_status_says(
    service: Any, replies: Any, status: int, body: bytes, kind: ErrorKind
) -> None:
    service.plan(replies.Step(status=status, body=body))

    with pytest.raises(ProviderError) as failed:
        ask(service)

    assert (failed.value.kind, failed.value.status) == (kind, status)


@pytest.mark.parametrize(
    ("status", "requests"), [(401, 1), (400, 1), (429, 4), (503, 4)]
)
def test_service_receives_a_new_attempt_only_for_an_error_that_may_pass(
    service: Any, replies: Any, status: int, requests: int
) -> None:
    service.plan(replies.Step(status=status))

    kind_of_failure(service)

    assert len(service.received) == requests


@pytest.mark.parametrize(
    ("header", "seconds"), [("12", 12.0), ("0.5", 0.5), ("Fri, 13 Nov 2026", None)]
)
def test_wait_the_service_asks_for_is_read_only_as_seconds(
    service: Any, replies: Any, header: str, seconds: float | None
) -> None:
    waits: list[float] = []
    service.plan(
        replies.Step(status=429, headers={"Retry-After": header}),
        replies.Step(body=replies.chat_completion()),
    )

    provider_for(settings(service.url), {}, sleep=waits.append).complete(REQUEST)

    assert waits == [1.0 if seconds is None else seconds]


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
def test_redirect_is_refused_and_the_other_host_receives_nothing(
    service: Any, other_service: Any, replies: Any, status: int
) -> None:
    """Followed, it would send the key, and for some statuses the text, to another host."""
    elsewhere = f"{other_service.url}/v1/chat/completions"
    service.plan(replies.Step(status=status, headers={"Location": elsewhere}))

    assert kind_of_failure(service) is ErrorKind.INVALID_REQUEST
    assert other_service.received == []
    assert len(service.received) == 1


@pytest.mark.parametrize(
    "body",
    [
        b"<html>gateway</html>",
        b"",
        b"[]",
        b'{"choices": []}',
        b'{"choices": [{"message": {"content": 7}}]}',
        b'{"choices": "none"}',
        b"\xff\xfe",
        b"[" * 100_000,
    ],
)
def test_answer_that_is_not_a_completion_is_a_failed_request(
    service: Any, replies: Any, body: bytes
) -> None:
    service.plan(replies.Step(body=body))

    assert kind_of_failure(service) is ErrorKind.TRANSIENT


def test_reply_that_is_not_a_text_is_a_failed_request(
    service: Any, replies: Any
) -> None:
    """Half of a surrogate pair cannot be written: kept, it would stop factai later."""
    service.plan(replies.Step(body=replies.chat_completion("a\ud800b")))

    assert kind_of_failure(service) is ErrorKind.TRANSIENT


def test_reply_larger_than_the_limit_is_not_read_and_not_asked_again(
    service: Any, replies: Any
) -> None:
    service.plan(replies.Step(body=replies.chat_completion("a" * 300 * 1024)))

    assert kind_of_failure(service) is ErrorKind.RESPONSE_TOO_LARGE
    assert len(service.received) == 1


def test_reply_as_large_as_the_limit_is_read(service: Any, replies: Any) -> None:
    empty = len(replies.chat_completion(""))
    text = "a" * (MAX_REPLY_BYTES - empty)
    service.plan(replies.Step(body=replies.chat_completion(text)))

    assert ask(service).text == text


def test_error_carries_no_text_of_the_service_and_no_key(
    service: Any, replies: Any
) -> None:
    """A service may repeat the prompt in its error; the key goes only to the service."""
    said = json.dumps({"error": {"message": "invalid: QUESTION-MARKER-91c2"}}).encode()
    service.plan(replies.Step(status=400, body=said))
    provider = provider_for(
        settings(service.url, "LOCAL_MODEL_KEY"), {"LOCAL_MODEL_KEY": KEY}
    )

    with pytest.raises(ProviderError) as failed:
        provider.complete(REQUEST)

    shown = f"{failed.value!r} {failed.value} {failed.value.__cause__!r}"
    assert "MARKER" not in shown
    assert KEY not in shown
    assert KEY not in repr(provider) + repr(vars(provider))


def test_service_that_cannot_be_reached_is_an_error_that_may_pass() -> None:
    with socket.socket() as unused:
        unused.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{unused.getsockname()[1]}"

    with pytest.raises(ProviderError) as failed:
        provider_for(settings(url), {}, sleep=no_waits).complete(REQUEST)

    assert failed.value.kind is ErrorKind.TRANSIENT
