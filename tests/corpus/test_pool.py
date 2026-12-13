"""Tests of the processes that run calls on untrusted text."""

import operator
import os
import threading
import time
from multiprocessing import Pipe

import pytest

from factai.corpus.analysis.pool import Failure, Pool, serve


def outcomes(pool: Pool[str]) -> dict[str, object]:
    ended = {}
    while pool.pending:
        key, outcome = pool.next_outcome()
        ended[key] = outcome
    return ended


def test_each_call_gives_its_result_under_its_key() -> None:
    with Pool[str](2) as pool:
        for number in range(7):
            pool.submit(f"square-{number}", operator.mul, (number, number), 30)

        ended = outcomes(pool)

    assert ended == {f"square-{number}": number * number for number in range(7)}


def test_call_that_passes_its_time_costs_its_process_and_the_others_go_on() -> None:
    with Pool[str](2) as pool:
        pool.submit("never ends", time.sleep, (600,), 0.3)
        pool.submit("ends", operator.add, (2, 3), 30)
        pool.submit("ends later", operator.add, (4, 5), 30)
        started = time.monotonic()

        ended = outcomes(pool)

    assert ended == {"never ends": Failure.TIMEOUT, "ends": 5, "ends later": 9}
    assert time.monotonic() - started < 5


def test_process_that_dies_and_call_that_raises_are_failures_of_their_calls() -> None:
    """Whatever a text makes a parser do, the other documents are analysed."""
    with Pool[str](1) as pool:
        pool.submit("dies", os._exit, (3,), 30)
        pool.submit("raises", operator.truediv, (1, 0), 30)
        pool.submit("ends", operator.add, (2, 3), 30)

        ended = outcomes(pool)

    assert ended == {"dies": Failure.ERROR, "raises": Failure.ERROR, "ends": 5}


def test_time_of_a_call_does_not_count_the_wait_for_a_free_process() -> None:
    """Three calls of 0.4 s on one process, each with 1 s: the third starts after 0.8 s."""
    with Pool[str](1) as pool:
        for name in ("first", "second", "third"):
            pool.submit(name, time.sleep, (0.4,), 1.0)

        ended = outcomes(pool)

    assert ended == {"first": None, "second": None, "third": None}


def test_closing_ends_the_processes_whatever_they_are_doing() -> None:
    pool = Pool[str](2)
    pool.submit("ends", operator.add, (1, 1), 30)
    pool.submit("never ends", time.sleep, (600,), 600)
    assert pool.next_outcome() == ("ends", 2)
    started = time.monotonic()

    pool.close()

    assert time.monotonic() - started < 3


def test_asking_for_an_outcome_when_no_call_is_pending_is_a_mistake() -> None:
    with Pool[str](1) as pool, pytest.raises(LookupError):
        pool.next_outcome()


def test_error_of_a_call_is_not_sent_back_with_what_it_quotes() -> None:
    """An error of a parser may quote the line it stopped at: only the failure is told."""
    ours, theirs = Pipe()
    served = threading.Thread(target=serve, args=(theirs,))
    served.start()
    try:
        ours.send((int, ("not a number: SECRET-MARKER",)))
        started = ours.recv()
        ended = ours.recv()
        ours.send((operator.add, (2, 3)))
        ours.recv()
        again = ours.recv()
    finally:
        ours.close()
        served.join()
        theirs.close()

    assert started == ("started", None)
    assert ended == ("ended", Failure.ERROR)
    assert again == ("ended", 5)
