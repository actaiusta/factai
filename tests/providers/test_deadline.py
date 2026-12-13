"""Tests of the time given to a call."""

import threading
import time

import pytest

from factai.providers import ErrorKind, ProviderError
from factai.providers.deadline import within


def test_call_that_ends_in_time_gives_its_result_or_its_error() -> None:
    def refused(left_behind: threading.Event) -> None:
        raise ProviderError(ErrorKind.AUTH)

    assert within(5, lambda left_behind: None) is None
    assert within(5, lambda left_behind: "reply") == "reply"
    with pytest.raises(ProviderError) as failed:
        within(5, refused)
    assert failed.value.kind is ErrorKind.AUTH


def test_call_that_never_ends_is_left_behind_when_the_time_is_over() -> None:
    released = threading.Event()
    told: list[threading.Event] = []

    def waits_forever(left_behind: threading.Event) -> None:
        told.append(left_behind)
        released.wait()

    started = time.monotonic()
    try:
        with pytest.raises(ProviderError) as failed:
            within(0.2, waits_forever)
        elapsed = time.monotonic() - started
    finally:
        released.set()

    assert failed.value.kind is ErrorKind.TIMEOUT
    assert 0.2 <= elapsed < 1
    assert told[0].is_set()
