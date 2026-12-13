"""Tests of the new attempts: which errors get one, after which wait, within which time."""

import threading

import pytest

from factai.providers import (
    CompletionRequest,
    CompletionResponse,
    ErrorKind,
    FinishReason,
    Message,
    ProviderError,
    Role,
)
from factai.providers.retrying import RetryingProvider

REQUEST = CompletionRequest(
    messages=(Message(Role.USER, "question"),), max_output_tokens=100, temperature=0
)
REPLY = CompletionResponse("answer", FinishReason.STOP)


class Service:
    """Answers each attempt with the next outcome; time passes only while waiting."""

    def __init__(self, *outcomes: CompletionResponse | ProviderError) -> None:
        self._outcomes = list(outcomes)
        self.now = 1000.0
        self.waits: list[float] = []
        self.time_left: list[float] = []

    def attempt(
        self,
        request: CompletionRequest,
        time_left_s: float,
        left_behind: threading.Event,
    ) -> CompletionResponse:
        self.time_left.append(time_left_s)
        outcome = self._outcomes.pop(0)
        if isinstance(outcome, ProviderError):
            raise outcome
        return outcome

    def sleep(self, seconds: float) -> None:
        self.waits.append(seconds)
        self.now += seconds

    def provider(self, timeout_s: float = 600) -> RetryingProvider:
        return RetryingProvider(
            "tested",
            self.attempt,
            timeout_s=timeout_s,
            clock=lambda: self.now,
            sleep=self.sleep,
        )


@pytest.mark.parametrize("kind", [ErrorKind.RATE_LIMIT, ErrorKind.TRANSIENT])
def test_error_that_may_pass_gets_three_new_attempts_with_growing_waits(
    kind: ErrorKind,
) -> None:
    service = Service(*[ProviderError(kind)] * 4)

    with pytest.raises(ProviderError) as failed:
        service.provider().complete(REQUEST)

    assert failed.value.kind is kind
    assert service.waits == [1, 4, 16]
    assert len(service.time_left) == 4


def test_reply_of_a_new_attempt_is_the_reply_of_the_request() -> None:
    service = Service(
        ProviderError(ErrorKind.TRANSIENT), ProviderError(ErrorKind.RATE_LIMIT), REPLY
    )

    assert service.provider().complete(REQUEST) == REPLY
    assert service.waits == [1, 4]


@pytest.mark.parametrize(
    "kind",
    [
        ErrorKind.AUTH,
        ErrorKind.INVALID_REQUEST,
        ErrorKind.CONTEXT_OVERFLOW,
        ErrorKind.TIMEOUT,
        ErrorKind.RESPONSE_TOO_LARGE,
    ],
)
def test_error_that_will_not_pass_gets_no_new_attempt(kind: ErrorKind) -> None:
    service = Service(ProviderError(kind), REPLY)

    with pytest.raises(ProviderError) as failed:
        service.provider().complete(REQUEST)

    assert failed.value.kind is kind
    assert service.waits == []


@pytest.mark.parametrize(
    ("asked", "waited"), [(7.5, 7.5), (0, 0), (60, 60), (3600, 60)]
)
def test_wait_the_provider_asks_for_replaces_the_fixed_one_up_to_a_minute(
    asked: float, waited: float
) -> None:
    service = Service(ProviderError(ErrorKind.RATE_LIMIT, retry_after_s=asked), REPLY)

    service.provider().complete(REQUEST)

    assert service.waits == [waited]


def test_every_attempt_is_given_the_time_the_request_has_left() -> None:
    service = Service(*[ProviderError(ErrorKind.TRANSIENT)] * 3, REPLY)

    service.provider(timeout_s=100).complete(REQUEST)

    assert service.time_left == [100, 99, 95, 79]


def test_wait_that_would_pass_the_time_limit_ends_the_request_with_its_error() -> None:
    """After 1 s and 4 s of waits, the wait of 16 s does not fit in the 15 s left."""
    service = Service(*[ProviderError(ErrorKind.RATE_LIMIT)] * 4)

    with pytest.raises(ProviderError) as failed:
        service.provider(timeout_s=20).complete(REQUEST)

    assert failed.value.kind is ErrorKind.RATE_LIMIT
    assert service.waits == [1, 4]
    assert len(service.time_left) == 3
