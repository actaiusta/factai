"""Removing archives: the archive of a repository, or those whose repository is gone.

An archive is first renamed, then its files are removed: under its own name it is
there whole or not at all, and a command that opens it meanwhile makes a new one.
"""

import contextlib
import errno
import os
import shutil
import sqlite3
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from . import locks
from .archive import IN_USE_LOCK, LOCKS_FOLDER
from .database import open_to_read
from .errors import (
    ArchiveFolderRefused,
    ArchiveInUse,
    FolderRefusal,
    LockBusy,
)
from .folders import OwnedFolder, open_corpora_folder
from .left_behind import REMOVING, archives_left_behind
from .location import archive_id
from .tables import meta
from .tables.findings import count_findings
from .tables.observations import count_and_latest

# How long `factai rm` waits for the other commands to leave the archive.
IN_USE_WAIT_SECONDS = 10.0
# A command that opened the folder before it was renamed may add a lock file to it while
# it is being removed; it leaves at once, and the removal is tried again.
_REMOVAL_TRIES = 10


@dataclass(frozen=True, slots=True)
class ArchiveSummary:
    folder: Path
    # The git folder of the repository as the archive records it.
    repository: Path
    # None when the database of the archive cannot be read.
    observations: int | None
    findings: int | None
    # The sum of the sizes of its files.
    bytes: int
    # The moment of the last observation, for the archives whose repository is gone.
    latest: datetime | None = None


def archive_to_remove(
    git_common_dir: Path, *, environment: Mapping[str, str], home: Path, user_id: int
) -> ArchiveSummary | None:
    """Describe the archive of a repository, or return None when it has none.

    No folder is made. Raises ArchiveFolderRefused as opening the archive does.
    """
    try:
        corpora = open_corpora_folder(
            environment=environment, home=home, user_id=user_id, create=False
        )
    except FileNotFoundError:
        return None
    with corpora:
        try:
            return _summary(corpora, archive_id(git_common_dir), git_common_dir)
        except FileNotFoundError:
            return None


def archives_gone(
    *, environment: Mapping[str, str], home: Path, user_id: int
) -> tuple[ArchiveSummary, ...]:
    """Describe the archives whose repository is no longer at its recorded path.

    They are those of the note on a new archive, with those without observations too,
    in the same order. No folder is made.
    """
    left = archives_left_behind(
        environment=environment,
        home=home,
        user_id=user_id,
        with_empty=True,
        create=False,
    )
    if not left:
        return ()
    try:
        corpora = open_corpora_folder(
            environment=environment, home=home, user_id=user_id, create=False
        )
    except FileNotFoundError:
        return ()
    found: list[ArchiveSummary] = []
    with corpora:
        for one in left:
            try:
                summary = _summary(corpora, one.folder.name, one.git_common_dir)
            except (ArchiveFolderRefused, FileNotFoundError):
                continue
            found.append(
                ArchiveSummary(
                    summary.folder,
                    one.git_common_dir,
                    one.observations,
                    summary.findings,
                    summary.bytes,
                    one.latest,
                )
            )
    return tuple(found)


def remove_archives(
    archives: Sequence[ArchiveSummary],
    *,
    environment: Mapping[str, str],
    home: Path,
    user_id: int,
) -> None:
    """Remove the archives, each whole, in their order.

    Raises ArchiveInUse when another command keeps one open for longer than
    IN_USE_WAIT_SECONDS: those before it are removed, it and those after are not.
    """
    if not archives:
        return
    with open_corpora_folder(
        environment=environment, home=home, user_id=user_id, create=False
    ) as corpora:
        _finish_interrupted(corpora)
        for archive in archives:
            _remove(corpora, archive.folder.name)


def _remove(corpora: OwnedFolder, name: str) -> None:
    with (
        corpora.subfolder(name, create=False) as folder,
        folder.subfolder(LOCKS_FOLDER) as locks_folder,
    ):
        try:
            with locks.alone(locks_folder, IN_USE_LOCK, IN_USE_WAIT_SECONDS):
                removing = REMOVING + name
                os.rename(
                    name,
                    removing,
                    src_dir_fd=corpora.descriptor,
                    dst_dir_fd=corpora.descriptor,
                )
                moved = os.stat(
                    removing, dir_fd=corpora.descriptor, follow_symlinks=False
                )
                if not os.path.samestat(moved, os.fstat(folder.descriptor)):
                    os.rename(
                        removing,
                        name,
                        src_dir_fd=corpora.descriptor,
                        dst_dir_fd=corpora.descriptor,
                    )
                    raise ArchiveFolderRefused(folder.path, FolderRefusal.REPLACED)
                _remove_tree(corpora, removing)
        except LockBusy:
            raise ArchiveInUse(folder.path) from None


def _finish_interrupted(corpora: OwnedFolder) -> None:
    """Remove what an interrupted removal left: folders no command opens any more."""
    for name in corpora.names():
        if not name.startswith(REMOVING):
            continue
        try:
            # Only a folder of the user, as an archive is: never what a link points to.
            corpora.subfolder(name, create=False).close()
        except (ArchiveFolderRefused, FileNotFoundError):
            continue
        _remove_tree(corpora, name)


def _remove_tree(corpora: OwnedFolder, name: str) -> None:
    for attempt in range(1, _REMOVAL_TRIES + 1):
        try:
            shutil.rmtree(name, dir_fd=corpora.descriptor)
            return
        except FileNotFoundError:
            if not _exists(corpora, name):
                return
        except OSError as error:
            if error.errno != errno.ENOTEMPTY or attempt == _REMOVAL_TRIES:
                raise


def _exists(corpora: OwnedFolder, name: str) -> bool:
    try:
        os.stat(name, dir_fd=corpora.descriptor, follow_symlinks=False)
    except FileNotFoundError:
        return False
    return True


def _summary(corpora: OwnedFolder, name: str, repository: Path) -> ArchiveSummary:
    with corpora.subfolder(name, create=False) as folder:
        size = _size(folder)
        counted = _counted(folder)
    if counted is None:
        return ArchiveSummary(folder.path, repository, None, None, size)
    recorded, observations, findings = counted
    return ArchiveSummary(
        folder.path, recorded or repository, observations, findings, size
    )


def _counted(folder: OwnedFolder) -> tuple[Path | None, int, int] | None:
    """The recorded git folder and the counts, or None when the database is not read."""
    try:
        connection = open_to_read(folder)
    except sqlite3.Error:
        return None
    if connection is None:
        return None
    try:
        about = meta.read(connection)
        observations, _ = count_and_latest(connection)
        findings = count_findings(connection)
    except sqlite3.Error:
        return None
    finally:
        connection.close()
    recorded = None if about is None else about.git_common_dir
    return recorded, observations, findings


def _size(folder: OwnedFolder) -> int:
    total = 0
    for _, _, names, descriptor in os.fwalk(
        ".", dir_fd=folder.descriptor, follow_symlinks=False
    ):
        for name in names:
            # A file removed meanwhile, as a lock or a journal, weighs nothing.
            with contextlib.suppress(FileNotFoundError):
                total += os.stat(name, dir_fd=descriptor, follow_symlinks=False).st_size
    return total
