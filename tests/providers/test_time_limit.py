"""Tests of the time limit of a request, on services that are slow in three ways."""

import time
from collections.abc import Callable
from typing import Any

import pytest

from factai.config.address import service_address
from factai.providers import (
    CompletionRequest,
    ErrorKind,
    Message,
    ProviderError,
    Role,
)
from factai.providers.adapters.anthropic import AnthropicService
from factai.providers.adapters.gemini import GeminiService
from factai.providers.adapters.local import LocalService
from factai.providers.adapters.openai import OpenAIService
from factai.providers.retrying import Attempt, RetryingProvider

TIME_LIMIT_S = 1.0
# What starting a thread and noticing the end of the time may add.
MARGIN_S = 0.5
REQUEST = CompletionRequest(
    # No temperature: one of the adapters takes none.
    messages=(Message(Role.USER, "question"),),
    max_output_tokens=100,
    temperature=None,
)

ADAPTERS: dict[str, Callable[[str], Attempt]] = {
    "local": lambda url: LocalService(service_address(f"{url}/v1"), "m", None),
    "anthropic": lambda url: AnthropicService("m", "key", service=url),
    "openai": lambda url: OpenAIService("m", "key", service=f"{url}/v1"),
    "gemini": lambda url: GeminiService("m", "key", service=url),
}


def reply_for(adapter: str, replies: Any) -> bytes:
    if adapter == "anthropic":
        return bytes(replies.anthropic_message("a" * 2000))
    if adapter == "gemini":
        return bytes(replies.gemini_reply("a" * 2000))
    return bytes(replies.chat_completion("a" * 2000))


def timed_failure(adapter: str, url: str) -> tuple[ErrorKind, float]:
    provider = RetryingProvider(adapter, ADAPTERS[adapter](url), timeout_s=TIME_LIMIT_S)
    started = time.monotonic()
    with pytest.raises(ProviderError) as failed:
        provider.complete(REQUEST)
    return failed.value.kind, time.monotonic() - started


@pytest.mark.parametrize("adapter", ADAPTERS)
def test_reply_sent_a_byte_at_a_time_is_cut_at_the_time_limit(
    adapter: str, service: Any, replies: Any
) -> None:
    """Every byte arrives before any wait of the connection runs out: 2,000 bytes, 200 s."""
    service.plan(replies.Step(body=reply_for(adapter, replies), byte_every_s=0.1))

    kind, elapsed = timed_failure(adapter, service.url)

    assert kind is ErrorKind.TIMEOUT
    assert TIME_LIMIT_S <= elapsed < TIME_LIMIT_S + MARGIN_S
    assert len(service.received) == 1


@pytest.mark.parametrize("adapter", ADAPTERS)
def test_service_that_never_answers_is_left_at_the_time_limit(
    adapter: str, service: Any, replies: Any
) -> None:
    service.plan(replies.Step(wait_s=60))

    kind, elapsed = timed_failure(adapter, service.url)

    assert kind is ErrorKind.TIMEOUT
    assert elapsed < TIME_LIMIT_S + MARGIN_S
    assert len(service.received) == 1


@pytest.mark.parametrize("adapter", ADAPTERS)
def test_service_silent_halfway_through_its_reply_is_left_at_the_time_limit(
    adapter: str, service: Any, replies: Any
) -> None:
    """The wait of a connection starts again at every byte: 0.6 s, then silence for 1 s more."""
    service.plan(
        replies.Step(body=reply_for(adapter, replies), wait_s=0.6, silent_after=100)
    )

    kind, elapsed = timed_failure(adapter, service.url)

    assert kind is ErrorKind.TIMEOUT
    assert elapsed < TIME_LIMIT_S + MARGIN_S
    assert len(service.received) == 1


@pytest.mark.parametrize("adapter", ADAPTERS)
def test_slow_refusal_leaves_no_time_for_a_new_attempt(
    adapter: str, service: Any, replies: Any
) -> None:
    """After 0.6 s, the wait of 1 s before a new attempt would pass the limit of 1 s."""
    service.plan(replies.Step(status=503, wait_s=0.6))

    kind, elapsed = timed_failure(adapter, service.url)

    assert kind is ErrorKind.TRANSIENT
    assert elapsed < TIME_LIMIT_S + MARGIN_S
    assert len(service.received) == 1


@pytest.mark.parametrize("adapter", ADAPTERS)
def test_quick_refusals_get_new_attempts_only_while_the_time_lasts(
    adapter: str, service: Any, replies: Any
) -> None:
    """With 3 s: attempts at 0 s and at 1 s; the wait of 4 s would pass the limit."""
    service.plan(replies.Step(status=503))
    provider = RetryingProvider(adapter, ADAPTERS[adapter](service.url), timeout_s=3)

    started = time.monotonic()
    with pytest.raises(ProviderError) as failed:
        provider.complete(REQUEST)
    elapsed = time.monotonic() - started

    assert failed.value.kind is ErrorKind.TRANSIENT
    assert 1 <= elapsed < 1 + MARGIN_S
    assert len(service.received) == 2
