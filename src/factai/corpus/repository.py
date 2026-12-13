"""The repository a command works on: where it is, and which commit it is at."""

import hashlib
import os
import re
import stat
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from .git import Git, GitFailed, GitNotFound
from .gitconfig import ValueNotKnown, core_worktree

_HEXADECIMAL = re.compile(r"[0-9a-f]+")
# More than any file read here holds: a configuration, the path of a worktree.
_MOST_READ_BYTES = 1024 * 1024


class RepositoryProblem(Enum):
    """Why a folder is not a repository factai can read."""

    NO_GIT = "no_git"
    # Not inside a repository, or inside one that has no working folder.
    NO_WORK_TREE = "no_work_tree"
    NO_COMMIT = "no_commit"
    UNKNOWN_OBJECT_FORMAT = "unknown_object_format"


class NotARepository(Exception):
    def __init__(self, problem: RepositoryProblem) -> None:
        super().__init__(problem)
        self.problem = problem


class GitFolderRefusal(Enum):
    """Why the git folder a repository names is not taken as its own."""

    SYMBOLIC_LINK = "symbolic_link"
    DOES_NOT_LEAD_BACK = "does_not_lead_back"


class GitFolderRefused(Exception):
    """The `.git` of the repository leads to a git folder that does not lead back.

    The archive of a repository is found from its git folder: a repository that
    could name any git folder would read and write the archive of another project.
    """

    def __init__(self, root: Path, refusal: GitFolderRefusal) -> None:
        super().__init__(root, refusal)
        self.root = root
        self.refusal = refusal


@dataclass(frozen=True)
class Repository:
    root: Path
    # Resolved: it names the archive of the repository, the same from every worktree.
    git_common_dir: Path
    # The hash git names its objects with: `sha1` or `sha256`.
    object_format: str
    revision: str


def open_repository(folder: Path, git: Git) -> Repository:
    """Return the repository a folder is in; raise NotARepository or GitFolderRefused."""
    try:
        root = Path(os.fsdecode(_line(git.run(folder, "rev-parse", "--show-toplevel"))))
        # Written relative to the folder the command ran in.
        common = _line(git.run(folder, "rev-parse", "--git-common-dir"))
        object_format = _line(git.run(folder, "rev-parse", "--show-object-format"))
    except GitNotFound:
        raise NotARepository(RepositoryProblem.NO_GIT) from None
    except GitFailed:
        raise NotARepository(RepositoryProblem.NO_WORK_TREE) from None
    try:
        revision = _line(git.run(folder, "rev-parse", "HEAD")).decode("ascii")
        digits = hashlib.new(object_format.decode("ascii")).digest_size * 2
    except GitFailed:
        raise NotARepository(RepositoryProblem.NO_COMMIT) from None
    except ValueError:
        # UnicodeDecodeError too: a name that is not one of a hash.
        raise NotARepository(RepositoryProblem.UNKNOWN_OBJECT_FORMAT) from None
    if len(revision) != digits or not _HEXADECIMAL.fullmatch(revision):
        raise NotARepository(RepositoryProblem.NO_COMMIT)
    git_common_dir = Path(os.path.realpath(folder / os.fsdecode(common)))
    _check_leads_back(root, git_common_dir)
    return Repository(root, git_common_dir, object_format.decode("ascii"), revision)


def _line(written: bytes) -> bytes:
    # One line end is of git; any other is of the path.
    return written.removesuffix(b"\n")


def _check_leads_back(root: Path, git_common_dir: Path) -> None:
    """Raise GitFolderRefused unless the git folder is the one of this repository."""
    entry = root / ".git"
    try:
        kind = os.lstat(entry).st_mode
    except OSError:
        raise GitFolderRefused(root, GitFolderRefusal.DOES_NOT_LEAD_BACK) from None
    if stat.S_ISLNK(kind):
        raise GitFolderRefused(root, GitFolderRefusal.SYMBOLIC_LINK)
    if stat.S_ISDIR(kind):
        if Path(os.path.realpath(entry)) == git_common_dir:
            return
    elif _lists_as_worktree(git_common_dir, entry) or _names_as_work_tree(
        git_common_dir, root
    ):
        return
    raise GitFolderRefused(root, GitFolderRefusal.DOES_NOT_LEAD_BACK)


def _lists_as_worktree(git_common_dir: Path, entry: Path) -> bool:
    """Tell whether the git folder lists this `.git` file among its worktrees."""
    try:
        worktrees = sorted((git_common_dir / "worktrees").iterdir())
    except OSError:
        return False
    for worktree in worktrees:
        listed = _read(worktree / "gitdir")
        if listed is None:
            continue
        # A relative path is written from the folder of the worktree.
        target = worktree / os.fsdecode(_line(listed))
        if os.path.realpath(target) == os.path.realpath(entry):
            return True
    return False


def _names_as_work_tree(git_common_dir: Path, root: Path) -> bool:
    """Tell whether the configuration of the git folder names this root as its work tree."""
    content = _read(git_common_dir / "config")
    if content is None:
        return False
    try:
        named = core_worktree(content)
    except ValueNotKnown:
        return False
    if named is None:
        return False
    # A relative path is written from the git folder.
    return os.path.realpath(git_common_dir / named) == os.path.realpath(root)


def _read(path: Path) -> bytes | None:
    try:
        with path.open("rb") as file:
            return file.read(_MOST_READ_BYTES)
    except OSError:
        return None
