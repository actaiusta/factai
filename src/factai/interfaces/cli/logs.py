"""The log of a command: on standard error, and in the file of --log when there is one."""

import contextlib
import logging
import time
from collections.abc import Iterator
from typing import TextIO

from factai.view import for_terminal

# Without -v only what goes wrong is written; -v adds the steps, -vv their detail.
_LEVELS = (logging.WARNING, logging.INFO, logging.DEBUG)


class _Formatter(logging.Formatter):
    """One line per record, in UTC, with what would act on a terminal escaped."""

    converter = staticmethod(time.gmtime)

    def __init__(self) -> None:
        super().__init__(
            "%(asctime)s.%(msecs)03dZ %(levelname)s %(name)s %(message)s",
            "%Y-%m-%dT%H:%M:%S",
        )

    def format(self, record: logging.LogRecord) -> str:
        return for_terminal(super().format(record))


@contextlib.contextmanager
def recording(verbosity: int, errors: TextIO, file: TextIO | None) -> Iterator[None]:
    """Record factai while the block runs, and nothing of the libraries it uses.

    A provider library configures logging when a variable of its own is set, and
    then records the options of each request, the prompt among them. With a handler
    that drops everything at the root, its configuration does nothing and its
    records go nowhere.
    """
    level = _LEVELS[min(verbosity, len(_LEVELS) - 1)]
    handlers: list[logging.Handler] = [logging.StreamHandler(errors)]
    handlers[0].setLevel(level)
    if file is not None:
        handlers.append(logging.StreamHandler(file))
        handlers[-1].setLevel(level if verbosity else logging.INFO)
    for handler in handlers:
        handler.setFormatter(_Formatter())
    factai, root = logging.getLogger("factai"), logging.getLogger()
    kept = (factai.level, factai.propagate, factai.handlers[:], root.handlers[:])
    factai.setLevel(min(handler.level for handler in handlers))
    factai.propagate = False
    factai.handlers[:] = handlers
    root.handlers[:] = [logging.NullHandler()]
    try:
        yield
    finally:
        for handler in handlers:
            handler.flush()
        factai.setLevel(kept[0])
        factai.propagate = kept[1]
        factai.handlers[:] = kept[2]
        root.handlers[:] = kept[3]
