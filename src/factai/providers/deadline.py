"""A call that ends within the time it is given, whatever it waits on."""

import queue
import threading
from collections.abc import Callable
from functools import partial
from typing import NoReturn, TypeVar

from .errors import ErrorKind, ProviderError

_Result = TypeVar("_Result")


def within(time_left_s: float, call: Callable[[threading.Event], _Result]) -> _Result:
    """Return what the call returns, or raise a timeout when the time is over.

    The call runs in a thread that is left behind when the time is over; it is
    given the event that tells it so, to stop at its next step.
    """
    # The time limit of an HTTP library holds for each wait, not for the reply: with
    # a limit of 2 s, a service silent halfway through its reply was waited on for 6.2 s.
    outcome: queue.SimpleQueue[Callable[[], _Result]] = queue.SimpleQueue()
    left_behind = threading.Event()

    def run() -> None:
        try:
            result = call(left_behind)
        except Exception as error:  # noqa: BLE001 - raised again where the call was made
            outcome.put(partial(_raise, error))
        else:
            outcome.put(lambda: result)

    threading.Thread(target=run, name="factai-request", daemon=True).start()
    try:
        ended = outcome.get(timeout=max(time_left_s, 0))
    except queue.Empty:
        left_behind.set()
        raise ProviderError(ErrorKind.TIMEOUT) from None
    return ended()


def _raise(error: Exception) -> NoReturn:
    raise error
