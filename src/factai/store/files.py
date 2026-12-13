"""Whole files inside an open folder, reached from the folder and never by their path."""

import contextlib
import os
import secrets

_USER_ALONE = 0o600


def exists(folder: int, name: str) -> bool:
    try:
        os.stat(name, dir_fd=folder, follow_symlinks=False)
    except FileNotFoundError:
        return False
    return True


def read(folder: int, name: str) -> bytes:
    with os.fdopen(os.open(name, os.O_RDONLY, dir_fd=folder), "rb") as file:
        return file.read()


def write(folder: int, name: str, content: bytes) -> None:
    """Write a file so that its name never shows a part of the content."""
    temporary = f".{name}.{secrets.token_hex(8)}.tmp"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
    try:
        with os.fdopen(
            os.open(temporary, flags, _USER_ALONE, dir_fd=folder), "wb"
        ) as file:
            file.write(content)
        os.rename(temporary, name, src_dir_fd=folder, dst_dir_fd=folder)
    finally:
        # After the rename the temporary name is gone; after a failure it must go.
        with contextlib.suppress(FileNotFoundError):
            os.unlink(temporary, dir_fd=folder)


def create_empty(folder: int, name: str) -> None:
    """Create an empty file unless one with this name is already there."""
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
    with contextlib.suppress(FileExistsError):
        os.close(os.open(name, flags, _USER_ALONE, dir_fd=folder))
