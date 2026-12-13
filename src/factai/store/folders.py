"""Opens the folders of the archive, using only folders that the user alone controls."""

import contextlib
import os
import stat
from collections.abc import Mapping
from pathlib import Path
from types import TracebackType
from typing import Self

from .errors import ArchiveFolderRefused, FolderRefusal
from .location import archive_id, data_folder

_USER_ALONE = 0o700
_OPEN_FOLDER = os.O_RDONLY | os.O_DIRECTORY
_GROUP_OR_OTHERS_WRITE = stat.S_IWGRP | stat.S_IWOTH


class OwnedFolder:
    """A folder of the user, held open: a folder put at its path later is not the one used."""

    def __init__(self, path: Path, descriptor: int, user_id: int) -> None:
        self._path = path
        self._descriptor: int | None = descriptor
        self._user_id = user_id

    @property
    def path(self) -> Path:
        """Where the folder was when it was opened; for messages, not for opening files."""
        return self._path

    @property
    def descriptor(self) -> int:
        """The open folder, to open its files relative to it."""
        if self._descriptor is None:
            raise ValueError("the folder is closed")
        return self._descriptor

    def subfolder(self, name: str, *, create: bool = True) -> "OwnedFolder":
        """Open a folder inside this one, with the same checks.

        A missing folder is created, or raises FileNotFoundError when ``create`` is false.
        """
        return _open_owned(self.descriptor, self._path, name, self._user_id, create)

    def is_at_its_path(self) -> bool:
        """Tell whether the folder at its path is still the one held open."""
        try:
            at_path = os.stat(self._path)
        except FileNotFoundError:
            return False
        return os.path.samestat(at_path, os.fstat(self.descriptor))

    def names(self) -> list[str]:
        """The names of the entries of the folder, in order."""
        return sorted(os.listdir(self.descriptor))

    def close(self) -> None:
        # The number of a closed descriptor is reused: forget it before closing.
        descriptor, self._descriptor = self._descriptor, None
        if descriptor is not None:
            os.close(descriptor)

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exception_type: type[BaseException] | None,
        exception: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()


def open_archive_folder(
    git_common_dir: Path,
    *,
    environment: Mapping[str, str],
    home: Path,
    user_id: int,
    create: bool = True,
) -> OwnedFolder:
    """Open the archive folder of a repository, creating the folders that are missing.

    Raises ArchiveFolderRefused when a folder under the data folder is a symbolic
    link, is not a folder, belongs to another user or can be written by others; with
    ``create`` false, FileNotFoundError when a folder is missing, and none is made.
    """
    with open_corpora_folder(
        environment=environment, home=home, user_id=user_id, create=create
    ) as corpora:
        return corpora.subfolder(archive_id(git_common_dir), create=create)


def open_corpora_folder(
    *, environment: Mapping[str, str], home: Path, user_id: int, create: bool = True
) -> OwnedFolder:
    """Open the folder that holds the archive of every repository, creating what is missing.

    Raises ArchiveFolderRefused and FileNotFoundError as `open_archive_folder` does.
    """
    root = data_folder(environment, home)
    if create:
        os.makedirs(root, mode=_USER_ALONE, exist_ok=True)
    # The data folder is used as it is, link included: it is the user's choice, and
    # with a umask of 002 other applications create it writable by the group.
    root_descriptor = os.open(root, _OPEN_FOLDER)
    try:
        factai = _open_owned(root_descriptor, root, "factai", user_id, create=create)
    finally:
        os.close(root_descriptor)
    with factai:
        return factai.subfolder("corpora", create=create)


def _open_owned(
    parent: int, parent_path: Path, name: str, user_id: int, create: bool
) -> OwnedFolder:
    if name in {"", ".", ".."} or os.sep in name or "\0" in name:
        raise ValueError(f"not the name of a folder: {name!r}")
    path = parent_path / name
    if create:
        with contextlib.suppress(FileExistsError):
            os.mkdir(name, _USER_ALONE, dir_fd=parent)
    try:
        descriptor = os.open(name, _OPEN_FOLDER | os.O_NOFOLLOW, dir_fd=parent)
    except FileNotFoundError:
        raise
    except OSError as error:
        entry = os.stat(name, dir_fd=parent, follow_symlinks=False)
        refusal = _refusal(entry, user_id)
        if refusal is None:
            raise
        raise ArchiveFolderRefused(path, refusal) from error
    # The open folder is checked, not its path: the path can change after the check.
    refusal = _refusal(os.fstat(descriptor), user_id)
    if refusal is not None:
        os.close(descriptor)
        raise ArchiveFolderRefused(path, refusal)
    return OwnedFolder(path, descriptor, user_id)


def _refusal(status: os.stat_result, user_id: int) -> FolderRefusal | None:
    if stat.S_ISLNK(status.st_mode):
        return FolderRefusal.SYMBOLIC_LINK
    if not stat.S_ISDIR(status.st_mode):
        return FolderRefusal.NOT_A_FOLDER
    if status.st_uid != user_id:
        return FolderRefusal.OTHER_OWNER
    if status.st_mode & _GROUP_OR_OTHERS_WRITE:
        return FolderRefusal.GROUP_OR_OTHERS_CAN_WRITE
    return None
