"""New attempts after an error that may pass, all within the time of one request."""

import threading
import time
from collections.abc import Callable
from typing import Protocol

from .api import CompletionRequest, CompletionResponse
from .deadline import within
from .errors import ErrorKind, ProviderError

# Seconds before the first, the second and the third new attempt.
WAITS_S = (1.0, 4.0, 16.0)
# The longest wait a provider may ask for.
LONGEST_ASKED_WAIT_S = 60.0
_MAY_PASS = frozenset({ErrorKind.RATE_LIMIT, ErrorKind.TRANSIENT})


class Attempt(Protocol):
    """One request to a service, with no new attempt of its own."""

    def __call__(
        self,
        request: CompletionRequest,
        time_left_s: float,
        left_behind: threading.Event,
    ) -> CompletionResponse: ...


class RetryingProvider:
    """A provider whose every request ends within a time limit, new attempts included."""

    def __init__(
        self,
        name: str,
        attempt: Attempt,
        *,
        timeout_s: float,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._name = name
        self._attempt = attempt
        self._timeout_s = timeout_s
        self._clock = clock
        self._sleep = sleep

    @property
    def name(self) -> str:
        return self._name

    def complete(self, request: CompletionRequest) -> CompletionResponse:
        end = self._clock() + self._timeout_s
        waits = iter(WAITS_S)
        while True:
            time_left_s = end - self._clock()
            if time_left_s <= 0:
                raise ProviderError(ErrorKind.TIMEOUT)
            try:
                return within(time_left_s, self._once(request, time_left_s))
            except ProviderError as error:
                wait_s = next(waits, None) if error.kind in _MAY_PASS else None
                if wait_s is None:
                    raise
                if error.retry_after_s is not None:
                    wait_s = min(error.retry_after_s, LONGEST_ASKED_WAIT_S)
                # No time for another attempt: the error says why there is no reply.
                if self._clock() + wait_s >= end:
                    raise
            self._sleep(wait_s)

    def _once(
        self, request: CompletionRequest, time_left_s: float
    ) -> Callable[[threading.Event], CompletionResponse]:
        return lambda left_behind: self._attempt(request, time_left_s, left_behind)
