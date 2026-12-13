"""The files of the working folder, read without ever following a symbolic link."""

import hashlib
import os
import stat
from dataclasses import dataclass
from pathlib import Path
from types import TracebackType
from typing import Self

# Bytes looked at to tell a file that is not text.
HEAD_BYTES = 8192
# Larger files are not read as documents: they are measured before they are decoded.
LARGEST_DOCUMENT_BYTES = 2 * 1024 * 1024

_PIECE_BYTES = 1024 * 1024
_FOLDER = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
# Without waiting: opening a pipe that nobody writes to would never end.
_FILE = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
_NOT_A_PATH_PART = frozenset({b"", b".", b".."})


class WorkingFileUnreadable(Exception):
    """A file of the working folder cannot be opened by the user who runs factai."""

    def __init__(self, path: bytes) -> None:
        super().__init__(path)
        self.path = path


@dataclass(frozen=True)
class Missing:
    """Nothing is at the path."""


@dataclass(frozen=True)
class Link:
    """A symbolic link: it is not followed, and git records where it points."""

    target: bytes


@dataclass(frozen=True)
class Folder:
    """A folder where git knows a file or a repository inside the repository."""


@dataclass(frozen=True)
class NotAFile:
    """What cannot be read as a file: a pipe, a device, or a path that goes through a link."""


@dataclass(frozen=True)
class Content:
    """A regular file, as it is in the working folder."""

    size: int
    # The hash git would give these bytes as a blob.
    git_id: str
    fingerprint: str
    head: bytes
    # None for a file larger than a document may be: it is measured, not kept.
    data: bytes | None


Found = Missing | Link | Folder | NotAFile | Content


class WorkingFolder:
    """Reads the files of a repository through folders opened one inside the other.

    A path is never given whole to the system, which would follow a link at any
    of its parts and read a file outside the repository.
    """

    def __init__(self, root: Path, object_format: str) -> None:
        self._object_format = object_format
        self._root = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        # The folders of the last path read, outermost first: paths read in order
        # share most of them, and few descriptors stay open.
        self._open: list[tuple[bytes, int]] = []

    def read(self, path: bytes) -> Found:
        """Return what is at a path, written from the root with `/` between its parts."""
        *folders, name = path.split(b"/")
        if not _NOT_A_PATH_PART.isdisjoint((*folders, name)):
            return NotAFile()
        parent = self._folder(folders)
        if not isinstance(parent, int):
            return parent
        try:
            descriptor = os.open(name, _FILE, dir_fd=parent)
        except FileNotFoundError:
            return Missing()
        except PermissionError:
            raise WorkingFileUnreadable(path) from None
        except OSError:
            # A link, which is not followed, or what cannot be opened as a file.
            return _unopened(name, parent)
        try:
            kind = os.fstat(descriptor).st_mode
            if stat.S_ISDIR(kind):
                return Folder()
            if not stat.S_ISREG(kind):
                return NotAFile()
            return self._content(descriptor)
        finally:
            os.close(descriptor)

    def _folder(self, folders: list[bytes]) -> int | Missing | NotAFile:
        shared = 0
        while (
            shared < len(folders)
            and shared < len(self._open)
            and self._open[shared][0] == folders[shared]
        ):
            shared += 1
        while len(self._open) > shared:
            os.close(self._open.pop()[1])
        parent = self._open[-1][1] if self._open else self._root
        for name in folders[shared:]:
            try:
                parent = os.open(name, _FOLDER, dir_fd=parent)
            except FileNotFoundError:
                return Missing()
            except PermissionError:
                raise WorkingFileUnreadable(b"/".join(folders)) from None
            except OSError:
                found = _unopened(name, parent)
                # Behind a link the path is not followed; behind a file there is nothing.
                return NotAFile() if isinstance(found, Link) else Missing()
            self._open.append((name, parent))
        return parent

    def _content(self, descriptor: int) -> Content:
        declared = os.fstat(descriptor).st_size
        git_id = hashlib.new(self._object_format, b"blob %d\0" % declared)
        fingerprint = hashlib.sha256()
        head = b""
        kept: list[bytes] | None = []
        size = 0
        while piece := os.read(descriptor, _PIECE_BYTES):
            if not size:
                head = piece[:HEAD_BYTES]
            git_id.update(piece)
            fingerprint.update(piece)
            size += len(piece)
            if kept is not None:
                kept.append(piece)
                if size > LARGEST_DOCUMENT_BYTES:
                    kept = None
        data = None if kept is None else b"".join(kept)
        if size != declared and data is not None:
            # Written while it was read: the name git gives it starts with its size.
            git_id = hashlib.new(self._object_format, b"blob %d\0" % size + data)
        return Content(size, git_id.hexdigest(), fingerprint.hexdigest(), head, data)

    def close(self) -> None:
        while self._open:
            os.close(self._open.pop()[1])
        os.close(self._root)

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exception_type: type[BaseException] | None,
        exception: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()


def _unopened(name: bytes, parent: int) -> Link | NotAFile:
    try:
        if stat.S_ISLNK(os.lstat(name, dir_fd=parent).st_mode):
            return Link(os.readlink(name, dir_fd=parent))
    except OSError:
        return NotAFile()
    return NotAFile()
