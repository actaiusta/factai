"""The database of the archive: one SQLite file inside the folder of the archive."""

import contextlib
import os
import sqlite3
import stat
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import quote

from . import files
from .errors import (
    ArchiveCorrupted,
    ArchiveFolderRefused,
    ArchiveProblem,
    FolderRefusal,
)
from .folders import OwnedFolder

FILE_NAME = "factai.db"
_LOCK_WAIT_SECONDS = 10
_NOT_A_DATABASE = frozenset({sqlite3.SQLITE_NOTADB, sqlite3.SQLITE_CORRUPT})


class Database:
    """An open database: every statement runs inside `reading` or `transaction`."""

    def __init__(self, connection: sqlite3.Connection, folder: Path) -> None:
        self._connection = connection
        self._folder = folder

    @contextlib.contextmanager
    def reading(self) -> Iterator[sqlite3.Connection]:
        """Give the connection for statements that change nothing."""
        with self._unreadable_as_corrupted():
            yield self._connection

    @contextlib.contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Give the connection for one change: all its statements are kept, or none."""
        with self._unreadable_as_corrupted():
            # The write lock is taken at once: two writers queue here, not halfway.
            self._connection.execute("BEGIN IMMEDIATE")
            try:
                yield self._connection
            except BaseException:
                self._connection.execute("ROLLBACK")
                raise
            self._connection.execute("COMMIT")

    def close(self) -> None:
        self._connection.close()

    @contextlib.contextmanager
    def _unreadable_as_corrupted(self) -> Iterator[None]:
        try:
            yield
        except sqlite3.DatabaseError as error:
            if error.sqlite_errorcode not in _NOT_A_DATABASE:
                raise
            problem = ArchiveProblem.UNREADABLE_DATABASE
            raise ArchiveCorrupted(self._folder, problem) from error


def open_database(folder: OwnedFolder) -> Database:
    """Open the database inside an open folder; a missing one is created empty.

    Raises ArchiveFolderRefused when another folder has taken the place of this one.
    """
    # SQLite opens by path, so the file is created here, inside the checked folder,
    # and SQLite may only open what exists: it never creates a database elsewhere.
    files.create_empty(folder.descriptor, FILE_NAME)
    address = f"file:{quote(os.fsencode(folder.path / FILE_NAME))}?mode=rw"
    connection = None
    try:
        connection = sqlite3.connect(
            address, uri=True, timeout=_LOCK_WAIT_SECONDS, isolation_level=None
        )
        connection.execute("PRAGMA foreign_keys = ON")
    except sqlite3.OperationalError:
        if connection is not None:
            connection.close()
        if not folder.is_at_its_path():
            raise ArchiveFolderRefused(folder.path, FolderRefusal.REPLACED) from None
        raise
    # The path was read again by SQLite after the folder was checked.
    if not folder.is_at_its_path():
        connection.close()
        raise ArchiveFolderRefused(folder.path, FolderRefusal.REPLACED)
    return Database(connection, folder.path)


def open_to_read(folder: OwnedFolder) -> sqlite3.Connection | None:
    """Open the database inside an open folder only to read it, creating no file beside it.

    Return None when the database is not a regular file of the folder, or when the
    folder is no longer at its path. Raises sqlite3.Error when SQLite cannot open it.
    """
    try:
        entry = os.stat(FILE_NAME, dir_fd=folder.descriptor, follow_symlinks=False)
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(entry.st_mode):
        return None
    # Opened with read only access, a database whose journal is not there makes SQLite
    # create the journal and its index beside it, and leave them (measured with SQLite
    # 3.45 and 3.53). Without a journal every row is in the file, which is then read as
    # one that does not change; with a journal, the two files exist already.
    journal = files.exists(folder.descriptor, f"{FILE_NAME}-wal")
    options = "mode=ro" if journal else "mode=ro&immutable=1"
    address = f"file:{quote(os.fsencode(folder.path / FILE_NAME))}?{options}"
    connection = sqlite3.connect(address, uri=True, timeout=_LOCK_WAIT_SECONDS)
    # The path was read again by SQLite after the folder was checked.
    if not folder.is_at_its_path():
        connection.close()
        return None
    return connection


def is_empty(connection: sqlite3.Connection) -> bool:
    """Tell whether the database has no table yet."""
    (tables,) = connection.execute("SELECT count(*) FROM sqlite_schema").fetchone()
    return bool(tables == 0)


def keep_readers_and_writer_apart(connection: sqlite3.Connection) -> None:
    """Set the journal mode in which readers never wait for the writer; it is kept."""
    connection.execute("PRAGMA journal_mode = WAL")
