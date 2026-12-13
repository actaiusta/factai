"""The archives left behind: knowledge kept for a repository that is no longer at its path.

The archive of a repository is found from the path of its git folder, so a repository
renamed or moved starts from an empty archive. These archives are only read, to say
where that knowledge stayed; none is opened for its findings, changed or adopted.
"""

import sqlite3
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from . import files, version
from .database import open_to_read
from .errors import ArchiveFolderRefused
from .folders import OwnedFolder, open_corpora_folder
from .tables import meta
from .tables.observations import count_and_latest

# The start of the name an archive takes while `factai rm` removes it: never an archive.
REMOVING = ".removing-"


@dataclass(frozen=True, slots=True)
class LeftArchive:
    folder: Path
    # The git folder of the repository, where it was when the archive was written.
    git_common_dir: Path
    observations: int
    # The moment of the last observation; None for an archive without one.
    latest: datetime | None


def archives_left_behind(
    *,
    environment: Mapping[str, str],
    home: Path,
    user_id: int,
    with_empty: bool = False,
    create: bool = True,
) -> tuple[LeftArchive, ...]:
    """Return the archives with observations whose repository is no longer at its path.

    The most recently used come first. An archive that cannot be read as this version
    writes it is left out; the archive just made has no observation, and is never one.
    ``with_empty`` adds those without observations, last; with ``create`` false, no
    folder is made, and a data folder without archives has none left behind.
    """
    try:
        corpora = open_corpora_folder(
            environment=environment, home=home, user_id=user_id, create=create
        )
    except FileNotFoundError:
        return ()
    with corpora:
        found = [
            left
            for name in corpora.names()
            if not name.startswith(REMOVING)
            and (left := _left_archive(corpora, name)) is not None
            and (with_empty or left.observations > 0)
            and not _still_there(left.git_common_dir)
        ]
    found.sort(
        key=lambda left: (
            left.latest is None,
            -left.latest.timestamp() if left.latest is not None else 0.0,
            left.folder.name,
        )
    )
    return tuple(found)


def _left_archive(corpora: OwnedFolder, name: str) -> LeftArchive | None:
    try:
        folder = corpora.subfolder(name, create=False)
    except (ArchiveFolderRefused, FileNotFoundError):
        return None
    with folder:
        if not _readable_schema(folder):
            return None
        try:
            connection = open_to_read(folder)
        except sqlite3.Error:
            return None
        if connection is None:
            return None
        try:
            about = meta.read(connection)
            count, latest = count_and_latest(connection)
        except sqlite3.Error:
            return None
        finally:
            connection.close()
    if about is None:
        return None
    # A relative path would be checked from the folder the command runs in.
    if not about.git_common_dir.is_absolute():
        return None
    if count == 0:
        return LeftArchive(folder.path, about.git_common_dir, 0, None)
    if latest is None:
        return None
    try:
        moment = datetime.fromisoformat(latest)
    except (TypeError, ValueError):
        return None
    if moment.tzinfo is None:
        return None
    return LeftArchive(folder.path, about.git_common_dir, count, moment)


def _readable_schema(folder: OwnedFolder) -> bool:
    try:
        content = files.read(folder.descriptor, version.FILE_NAME)
    except OSError:
        # Missing, a folder, or not readable: an archive that does not open.
        return False
    found = version.parse(content)
    return found is not None and found.schema <= version.SCHEMA


def _still_there(git_common_dir: Path) -> bool:
    try:
        return git_common_dir.exists()
    except OSError:
        # A path that cannot be checked, as one inside a folder the user cannot open,
        # is not said to be gone: os.path.exists would answer False there.
        return True
