"""The archive of a repository: opened whole, or not at all."""

import contextlib
import os
from collections.abc import Mapping
from pathlib import Path
from types import TracebackType
from typing import Self

from . import files, locks, tables, version
from .database import (
    FILE_NAME,
    Database,
    is_empty,
    keep_readers_and_writer_apart,
    open_database,
)
from .errors import (
    ArchiveCorrupted,
    ArchiveInUse,
    ArchiveMissing,
    ArchiveProblem,
    ArchiveTooNew,
    LockBusy,
)
from .folders import OwnedFolder, open_archive_folder
from .location import archive_id, data_folder
from .tables import meta
from .tables.meta import ArchiveMeta
from .texts import StoredTexts

_TEXTS_FOLDER = "blobs"
LOCKS_FOLDER = "locks"
_CREATION_LOCK = "creation"
# Shared by every process that has the archive open; `factai rm` takes it alone.
IN_USE_LOCK = "in-use"
# An archive removed again and again while it is opened is not opened after so many tries.
_REMOVED_TRIES = 10


class Archive:
    """What factai keeps about one repository."""

    def __init__(
        self,
        folder: Path,
        about: ArchiveMeta,
        database: Database,
        texts: StoredTexts,
        locks_folder: OwnedFolder,
        resources: contextlib.ExitStack,
        created: bool,
    ) -> None:
        self._folder = folder
        self._meta = about
        self._database = database
        self._texts = texts
        self._locks_folder = locks_folder
        self._resources = resources
        self._created = created

    @property
    def created(self) -> bool:
        """Whether this opening created the tables: the first command in the repository."""
        return self._created

    @property
    def folder(self) -> Path:
        """Where the archive is; for messages."""
        return self._folder

    @property
    def meta(self) -> ArchiveMeta:
        return self._meta

    @property
    def database(self) -> Database:
        """The tables of the archive: read and written by the modules of `tables`."""
        return self._database

    @property
    def texts(self) -> StoredTexts:
        return self._texts

    def lock(self, name: str) -> contextlib.AbstractContextManager[None]:
        """Hold the lock with this name, waiting while another process holds it."""
        return locks.held(self._locks_folder, name)

    def close(self) -> None:
        self._resources.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exception_type: type[BaseException] | None,
        exception: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()


def open_archive(
    git_common_dir: Path,
    *,
    environment: Mapping[str, str],
    home: Path,
    user_id: int,
    created_by: str,
    create: bool = True,
    alone_for: float | None = None,
) -> Archive:
    """Open the archive of a repository, creating it if it does not exist.

    ``created_by`` is the running version of factai, recorded in a new archive.
    Raises ArchiveFolderRefused, ArchiveTooNew or ArchiveCorrupted; an archive that
    is refused is left as it was found. With ``create`` false, a missing archive
    raises ArchiveMissing, and no folder is made. With ``alone_for``, no other command
    has the archive open while it is: they are waited for so many seconds at most, then
    ArchiveInUse is raised.
    """
    for _ in range(_REMOVED_TRIES):
        with contextlib.ExitStack() as resources:
            try:
                found = open_archive_folder(
                    git_common_dir,
                    environment=environment,
                    home=home,
                    user_id=user_id,
                    create=create,
                )
            except FileNotFoundError:
                if create:
                    # Removed between its creation and its opening.
                    continue
                raise ArchiveMissing(
                    data_folder(environment, home)
                    / "factai"
                    / "corpora"
                    / archive_id(git_common_dir)
                ) from None
            folder = resources.enter_context(found)
            try:
                locks_folder = resources.enter_context(folder.subfolder(LOCKS_FOLDER))
                held = _hold_in_use(resources, locks_folder, folder.path, alone_for)
            except FileNotFoundError:
                # The folder was removed after it was opened.
                continue
            if not held or not folder.is_at_its_path():
                # Removed while this process waited: open again, a new one if need be.
                continue
            _settle_version(folder)
            database = open_database(folder)
            resources.callback(database.close)
            expected = ArchiveMeta(
                version.SCHEMA, created_by, version.IDENTIFIERS, git_common_dir
            )
            about, created = _settle_tables(
                database, folder.path, expected, locks_folder
            )
            texts = StoredTexts(
                resources.enter_context(folder.subfolder(_TEXTS_FOLDER))
            )
            return Archive(
                folder.path,
                about,
                database,
                texts,
                locks_folder,
                resources.pop_all(),
                created,
            )
    raise ArchiveCorrupted(
        data_folder(environment, home)
        / "factai"
        / "corpora"
        / archive_id(git_common_dir),
        ArchiveProblem.REMOVED_WHILE_OPENED,
    )


def _hold_in_use(
    resources: contextlib.ExitStack,
    locks_folder: OwnedFolder,
    folder: Path,
    alone_for: float | None,
) -> bool:
    """Hold the lock of an open archive until the resources close.

    Shared by every command, or alone for ``alone_for`` seconds at most. Return False
    when the archive was removed while this process waited.
    """
    if alone_for is None:
        descriptor = locks.shared(locks_folder, IN_USE_LOCK)
        if descriptor is None:
            return False
        resources.callback(os.close, descriptor)
        return True
    try:
        resources.enter_context(locks.alone(locks_folder, IN_USE_LOCK, alone_for))
    except LockBusy:
        raise ArchiveInUse(folder) from None
    return True


def _settle_version(folder: OwnedFolder) -> None:
    """Refuse an archive this version must not open; mark a new one with its version."""
    content = _version_file(folder)
    if content is None and files.exists(folder.descriptor, FILE_NAME):
        # The database is created after the version file: a process that is creating
        # the archive right now has written the file since the first look.
        content = _version_file(folder)
        if content is None:
            raise ArchiveCorrupted(folder.path, ArchiveProblem.NO_VERSION)
    if content is None:
        # Written before the database: a stop between the two leaves a new archive.
        files.write(folder.descriptor, version.FILE_NAME, version.current())
        return
    found = version.parse(content)
    if found is None:
        raise ArchiveCorrupted(folder.path, ArchiveProblem.UNREADABLE_VERSION)
    if found.schema > version.SCHEMA:
        raise ArchiveTooNew(folder.path, found.schema, found.readable_since)


def _version_file(folder: OwnedFolder) -> bytes | None:
    try:
        return files.read(folder.descriptor, version.FILE_NAME)
    except FileNotFoundError:
        return None


def _settle_tables(
    database: Database, folder: Path, expected: ArchiveMeta, locks_folder: OwnedFolder
) -> tuple[ArchiveMeta, bool]:
    """Create the tables of a new archive; check that an existing one is the expected one.

    Say also whether this call created them.
    """
    created = False
    with database.reading() as connection:
        new = is_empty(connection)
    if new:
        # One process at a time: two that change the journal mode together can each
        # find the other's lock and stop at once (measured: 21 of 960 openings).
        with locks.held(locks_folder, _CREATION_LOCK):
            with database.reading() as connection:
                # Another process may have made it while this one waited its turn.
                new = is_empty(connection)
                if new:
                    keep_readers_and_writer_apart(connection)
            if new:
                with database.transaction() as connection:
                    tables.create(connection)
                    meta.write(connection, expected)
                    created = True
    with database.reading() as connection:
        found = meta.read(connection)
    if found is None:
        raise ArchiveCorrupted(folder, ArchiveProblem.NO_META)
    if found.schema != expected.schema:
        raise ArchiveCorrupted(folder, ArchiveProblem.VERSIONS_DISAGREE)
    if found.ids != expected.ids:
        raise ArchiveCorrupted(folder, ArchiveProblem.OTHER_IDENTIFIERS)
    if found.git_common_dir != expected.git_common_dir:
        raise ArchiveCorrupted(folder, ArchiveProblem.OTHER_REPOSITORY)
    return found, created
