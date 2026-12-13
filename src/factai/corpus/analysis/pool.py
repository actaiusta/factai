"""Processes that run calls on untrusted text, each call with a time limit.

A text built on purpose can keep a parser or an expression busy for hours, and a
thread cannot be stopped: a process can. A call that passes its limit costs its
process, and the others go on.
"""

import multiprocessing
import signal
import time
import warnings
from collections import deque
from collections.abc import Callable, Hashable
from dataclasses import dataclass
from enum import Enum
from multiprocessing.connection import Connection, wait
from multiprocessing.process import BaseProcess
from types import TracebackType
from typing import Generic, Self, TypeVar

_Key = TypeVar("_Key", bound=Hashable)

_STARTED = "started"
_ENDED = "ended"
_LAST_WORDS_SECONDS = 1


class Failure(Enum):
    """Why a call gave no result."""

    # It raised an error, or its process ended.
    ERROR = "error"
    TIMEOUT = "timeout"


@dataclass
class _Job(Generic[_Key]):
    key: _Key
    call: Callable[..., object]
    arguments: tuple[object, ...]
    limit_s: float


@dataclass
class _Worker(Generic[_Key]):
    process: BaseProcess
    connection: Connection
    job: _Job[_Key] | None = None
    # When its call must be over; None until the process says it has started it.
    until: float | None = None


class Pool(Generic[_Key]):
    """Runs calls in processes started when needed, as many as the size at most."""

    def __init__(self, size: int) -> None:
        self._size = max(size, 1)
        # Started anew, not copied from this process: a copy of a process that has
        # threads may stop forever on a lock one of them held.
        self._context = multiprocessing.get_context("spawn")
        self._workers: list[_Worker[_Key]] = []
        self._waiting: deque[_Job[_Key]] = deque()
        self._ended: deque[tuple[_Key, object]] = deque()

    def submit(
        self,
        key: _Key,
        call: Callable[..., object],
        arguments: tuple[object, ...],
        limit_s: float,
    ) -> None:
        """Queue a call: a function importable by name, with arguments that can be sent."""
        self._waiting.append(_Job(key, call, arguments, limit_s))

    @property
    def pending(self) -> bool:
        """Tell whether a call has not given its outcome yet."""
        return bool(
            self._waiting or self._ended or any(worker.job for worker in self._workers)
        )

    def next_outcome(self) -> tuple[_Key, object]:
        """Wait for a call to end and return its key with its result, or with a Failure."""
        while not self._ended:
            self._hand_out()
            busy = [worker for worker in self._workers if worker.job is not None]
            if not busy:
                raise LookupError("no call is pending")
            limits = [worker.until for worker in busy if worker.until is not None]
            patience = max(min(limits) - time.monotonic(), 0) if limits else None
            ready = wait([worker.connection for worker in busy], timeout=patience)
            for worker in busy:
                if worker.connection in ready:
                    self._hear(worker)
                elif worker.until is not None and worker.until <= time.monotonic():
                    self._dismiss(worker, Failure.TIMEOUT)
        return self._ended.popleft()

    def close(self) -> None:
        for worker in self._workers:
            worker.connection.close()
            if worker.job is None:
                # It waits for a call: the closed connection tells it to end.
                worker.process.join(_LAST_WORDS_SECONDS)
            if worker.process.is_alive():
                worker.process.kill()
                worker.process.join()
            worker.process.close()
        self._workers.clear()

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exception_type: type[BaseException] | None,
        exception: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()

    def _hand_out(self) -> None:
        while self._waiting:
            worker = next((one for one in self._workers if one.job is None), None)
            if worker is None:
                if len(self._workers) >= self._size:
                    return
                worker = self._hire()
            job = self._waiting.popleft()
            worker.job, worker.until = job, None
            try:
                worker.connection.send((job.call, job.arguments))
            except OSError:
                # The process ended while it waited for a call.
                self._dismiss(worker, Failure.ERROR)

    def _hire(self) -> _Worker[_Key]:
        ours, theirs = self._context.Pipe()
        process = self._context.Process(target=work, args=(theirs,), daemon=True)
        process.start()
        theirs.close()
        worker: _Worker[_Key] = _Worker(process, ours)
        self._workers.append(worker)
        return worker

    def _hear(self, worker: _Worker[_Key]) -> None:
        job = worker.job
        if job is None:
            return
        try:
            said, result = worker.connection.recv()
        except (EOFError, OSError):
            # The process ended without an outcome: out of memory, or a fault of a parser.
            self._dismiss(worker, Failure.ERROR)
            return
        if said == _STARTED:
            # Counted from here: starting a process and sending it a text take time
            # that is not of the call.
            worker.until = time.monotonic() + job.limit_s
            return
        worker.job, worker.until = None, None
        self._ended.append((job.key, result))

    def _dismiss(self, worker: _Worker[_Key], failure: Failure) -> None:
        job = worker.job
        worker.process.kill()
        worker.process.join()
        worker.process.close()
        worker.connection.close()
        self._workers.remove(worker)
        if job is not None:
            self._ended.append((job.key, failure))


def work(connection: Connection) -> None:
    """Run in a process of the pool: serve calls until the pool closes the connection."""
    # An interruption from the keyboard reaches every process: the pool ends them.
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    # A warning quotes the text it is about, and would write it to the terminal.
    warnings.simplefilter("ignore")
    serve(connection)


def serve(connection: Connection) -> None:
    """Run the calls received from a connection, answering each with its outcome."""
    while True:
        try:
            call, arguments = connection.recv()
        except EOFError:
            return
        connection.send((_STARTED, None))
        try:
            result = call(*arguments)
        except Exception:  # noqa: BLE001 - whatever a text makes a call raise is its failure
            # The error is not sent: it may quote the text.
            result = Failure.ERROR
        connection.send((_ENDED, result))
