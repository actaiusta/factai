"""The file of --log: a regular file of the user with one name, opened without waiting.

The path is often written relative, so inside the repository analysed, which may hold
at its place a link to a file of the user or a named pipe.
"""

import errno
import os
import stat
from enum import Enum
from pathlib import Path
from typing import TextIO

_FLAGS = (
    os.O_WRONLY
    | os.O_APPEND
    | os.O_CREAT
    | os.O_NOFOLLOW
    | os.O_NONBLOCK
    | os.O_NOCTTY
    | os.O_CLOEXEC
)
_USER_ALONE = 0o600


class LogFileRefusal(Enum):
    SYMBOLIC_LINK = "symbolic_link"
    NOT_A_REGULAR_FILE = "not_a_regular_file"
    MORE_THAN_ONE_NAME = "more_than_one_name"
    OTHER_OWNER = "other_owner"
    NOT_OPENED = "not_opened"


class LogFileRefused(Exception):
    def __init__(self, refusal: LogFileRefusal, error: int | None = None) -> None:
        super().__init__(refusal, error)
        self.refusal = refusal
        # The number of the error the system gave, when it would not open the file.
        self.error = error


def open_log(path: Path, user_id: int) -> TextIO:
    """Open the file to add lines to it, creating it for the user alone; raise LogFileRefused."""
    try:
        descriptor = os.open(path, _FLAGS, _USER_ALONE)
    except OSError as error:
        raise LogFileRefused(*_refusal_of(error)) from None
    try:
        found = os.fstat(descriptor)
        if not stat.S_ISREG(found.st_mode):
            raise LogFileRefused(LogFileRefusal.NOT_A_REGULAR_FILE)
        if found.st_nlink != 1:
            raise LogFileRefused(LogFileRefusal.MORE_THAN_ONE_NAME)
        if found.st_uid != user_id:
            raise LogFileRefused(LogFileRefusal.OTHER_OWNER)
        return os.fdopen(descriptor, "a", encoding="utf-8", errors="backslashreplace")
    except BaseException:
        os.close(descriptor)
        raise


def _refusal_of(error: OSError) -> tuple[LogFileRefusal, int | None]:
    if error.errno == errno.ELOOP:
        return LogFileRefusal.SYMBOLIC_LINK, None
    # A folder; a named pipe with no reader, which would otherwise make factai wait.
    if error.errno in (errno.EISDIR, errno.ENXIO):
        return LogFileRefusal.NOT_A_REGULAR_FILE, None
    return LogFileRefusal.NOT_OPENED, error.errno
