"""The paths git knows in a repository: those of the commit, of the index, and the new ones."""

from dataclasses import dataclass
from pathlib import Path

from .git import Git

LINK_MODE = "120000"
SUBMODULE_MODE = "160000"


class UnexpectedGitOutput(Exception):
    """A git command wrote something that is not the list it was asked for."""


@dataclass(frozen=True)
class Committed:
    """A file of the commit."""

    mode: str
    object_id: str


def committed_files(git: Git, root: Path) -> dict[bytes, Committed]:
    """Return the files of the commit the repository is at, by path."""
    listed = git.run(root, "ls-tree", "-r", "-z", "--full-tree", "HEAD")
    files = {}
    for entry in _entries(listed):
        described, path = _described(entry)
        try:
            mode, _kind, object_id = described.split(" ")
        except ValueError:
            raise UnexpectedGitOutput from None
        files[path] = Committed(mode, object_id)
    return files


def index_paths(git: Git, root: Path) -> set[bytes]:
    """Return the paths of the index."""
    listed = git.run(root, "ls-files", "-s", "-z")
    return {_described(entry)[1] for entry in _entries(listed)}


def untracked_paths(git: Git, root: Path) -> set[bytes]:
    """Return the paths git neither tracks nor ignores."""
    listed = git.run(root, "ls-files", "-o", "--exclude-standard", "-z")
    # A repository inside the repository is listed as a folder, with a final slash.
    return {entry.removesuffix(b"/") for entry in _entries(listed)}


def _entries(listed: bytes) -> list[bytes]:
    # With -z a path is written as it is, whatever bytes it holds.
    return [entry for entry in listed.split(b"\0") if entry]


def _described(entry: bytes) -> tuple[str, bytes]:
    described, tab, path = entry.partition(b"\t")
    if not tab or not path:
        raise UnexpectedGitOutput
    try:
        return described.decode("ascii"), path
    except UnicodeDecodeError:
        raise UnexpectedGitOutput from None
