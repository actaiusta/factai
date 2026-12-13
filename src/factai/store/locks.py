"""Locks between the processes that work on one archive: one file for each name."""

import contextlib
import fcntl
import os
import re
import time
from collections.abc import Iterator

from .errors import LockBusy
from .folders import OwnedFolder

_NAME = re.compile(r"[0-9A-Za-z][0-9A-Za-z._-]{0,127}")
_USER_ALONE = 0o600
# On macOS a creation racing with the removal of the same name can fail as if the
# folder were missing (measured: 5 of 8 threads stopped). A folder that is gone fails every time.
_CREATION_TRIES = 100
# How often a lock that is not to be waited for indefinitely is asked again.
_POLL_SECONDS = 0.05


@contextlib.contextmanager
def held(folder: OwnedFolder, name: str) -> Iterator[None]:
    """Hold the lock with this name, waiting while another process holds it.

    The system releases the lock of a process that dies, so no one waits for it.
    """
    if not _NAME.fullmatch(name):
        raise ValueError("not the name of a lock")
    descriptor = _acquire(folder.descriptor, name)
    try:
        yield
    finally:
        # Removed while still held: a process waiting on this file sees that it is
        # gone and starts again on a new one, so the folder does not fill with files.
        if _is_at_its_name(folder.descriptor, name, descriptor):
            os.unlink(name, dir_fd=folder.descriptor)
        os.close(descriptor)


def _acquire(folder: int, name: str) -> int:
    flags = os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW
    missing = 0
    while True:
        try:
            descriptor = os.open(name, flags, _USER_ALONE, dir_fd=folder)
        except FileNotFoundError:
            missing += 1
            if missing == _CREATION_TRIES:
                raise
            continue
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX)
            if _is_at_its_name(folder, name, descriptor):
                return descriptor
        except BaseException:
            os.close(descriptor)
            raise
        # The holder before this one removed the file: the lock just obtained is on
        # a file that no other process can reach any more.
        os.close(descriptor)


def _is_at_its_name(folder: int, name: str, descriptor: int) -> bool:
    try:
        at_name = os.stat(name, dir_fd=folder, follow_symlinks=False)
    except FileNotFoundError:
        return False
    return os.path.samestat(at_name, os.fstat(descriptor))


def shared(folder: OwnedFolder, name: str) -> int | None:
    """Take a lock that others may share, until its descriptor is closed.

    Waits while a process holds it alone. Returns None when the file was removed while
    waiting: whoever held it alone removed what it guarded. The file is never removed here.
    """
    if not _NAME.fullmatch(name):
        raise ValueError("not the name of a lock")
    descriptor = os.open(
        name,
        os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW,
        _USER_ALONE,
        dir_fd=folder.descriptor,
    )
    try:
        fcntl.flock(descriptor, fcntl.LOCK_SH)
        if _is_at_its_name(folder.descriptor, name, descriptor):
            return descriptor
    except BaseException:
        os.close(descriptor)
        raise
    os.close(descriptor)
    return None


@contextlib.contextmanager
def alone(folder: OwnedFolder, name: str, wait_seconds: float) -> Iterator[None]:
    """Hold a lock that no one shares, waiting at most so long; raise LockBusy after.

    The file is left in place: what it guards may be removed while it is held.
    """
    if not _NAME.fullmatch(name):
        raise ValueError("not the name of a lock")
    descriptor = os.open(
        name,
        os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW,
        _USER_ALONE,
        dir_fd=folder.descriptor,
    )
    try:
        deadline = time.monotonic() + wait_seconds
        while True:
            try:
                fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise LockBusy(name) from None
                time.sleep(_POLL_SECONDS)
        yield
    finally:
        os.close(descriptor)
