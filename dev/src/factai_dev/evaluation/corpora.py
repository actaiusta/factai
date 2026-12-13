"""The copy of each corpus at its revision, in the folder of the work."""

import re
import subprocess
from collections.abc import Mapping
from pathlib import Path

# The corpora are repositories of others: neither their hooks nor their configuration
# change what git does.
GIT = (
    "git",
    "-c",
    "core.hooksPath=/dev/null",
    "-c",
    "core.fsmonitor=false",
    "-c",
    "gc.auto=0",
    "-c",
    "protocol.ext.allow=never",
)
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")


class CopyFailed(Exception):
    """The copy of a corpus could not be made."""


class CopyOfAnother(Exception):
    """The folder of the copy holds a copy of another corpus."""

    def __init__(self, folder: Path) -> None:
        super().__init__(folder)
        self.folder = folder


def copy_at(
    url: str, revision: str, work: Path, environment: Mapping[str, str]
) -> Path:
    """Return the copy of a corpus at a revision, cloned only when it is not there yet.

    Raises CopyFailed or CopyOfAnother.
    """
    copy = copy_folder(url, work)
    if copy is None:
        raise CopyFailed
    git = {**git_environment(environment), "GIT_TERMINAL_PROMPT": "0"}
    if not (copy / ".git").is_dir():
        copy.parent.mkdir(parents=True, exist_ok=True)
        _git(git, None, "clone", "--quiet", "--no-checkout", "--", url, str(copy))
    elif _git(git, copy, "config", "--get", "remote.origin.url") != url:
        raise CopyOfAnother(copy)
    # A copy left at another revision, or with files changed, is put back.
    if (
        _git(git, copy, "rev-parse", "HEAD") != revision
        or _git(git, copy, "status", "--porcelain", "--untracked-files=no") != ""
        or not any(one.name != ".git" for one in copy.iterdir())
    ):
        _git(git, copy, "checkout", "--quiet", "--force", "--detach", revision)
    return copy


def git_environment(environment: Mapping[str, str]) -> dict[str, str]:
    """Return the environment without the variables that change what git does."""
    return {
        name: value
        for name, value in environment.items()
        if not name.startswith("GIT_")
    }


def copy_folder(url: str, work: Path) -> Path | None:
    """Return the folder of the copy of a corpus; None when its address names none."""
    name = url.rstrip("/").rsplit("/", 1)[-1].removesuffix(".git")
    return work / "corpora" / name if _NAME.fullmatch(name) else None


def _git(environment: Mapping[str, str], folder: Path | None, *arguments: str) -> str:
    done = subprocess.run(  # noqa: S603 - a list of arguments, no shell
        (*GIT, *arguments),
        cwd=folder,
        env=dict(environment),
        capture_output=True,
        check=False,
    )
    if done.returncode != 0:
        raise CopyFailed
    return done.stdout.decode("utf-8", "replace").strip()
