"""The documents of the commits of a copy, read with the commands git runs without filters."""

import hashlib
import subprocess
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import TracebackType
from typing import Self

from factai.corpus.documents import Text, judge
from factai.corpus.working import HEAD_BYTES, LARGEST_DOCUMENT_BYTES, Content

from .corpora import GIT

# Regular files, executable or not: links and submodules are no documents.
_REGULAR = (b"100644", b"100755")


class HistoryUnreadable(Exception):
    """git could not read the commits or the files of a copy."""


@dataclass(frozen=True)
class Tree:
    """The regular files of a commit: path to the identifier of their content."""

    files: Mapping[bytes, str]


def first_parents(
    copy: Path, revision: str, count: int, environment: Mapping[str, str]
) -> tuple[str, ...]:
    """Return the revision and up to `count` commits before it, along the first parents."""
    listed = _git(
        environment, copy, "rev-list", "--first-parent", "-n", str(count + 1), revision
    )
    return tuple(listed.decode("ascii").split())


def tree(copy: Path, commit: str, environment: Mapping[str, str]) -> Tree:
    listed = _git(environment, copy, "ls-tree", "-r", "-z", "--full-tree", commit)
    files = {}
    for entry in listed.split(b"\0"):
        if not entry:
            continue
        described, _, path = entry.partition(b"\t")
        mode, kind, identifier = described.split(b" ")
        if kind == b"blob" and mode in _REGULAR:
            files[path] = identifier.decode("ascii")
    return Tree(files)


class Blobs:
    """The contents of files by their identifier, from one `git cat-file --batch`."""

    def __init__(self, copy: Path, environment: Mapping[str, str]) -> None:
        self._process = subprocess.Popen(  # noqa: S603 - a list of arguments, no shell
            (*GIT, "cat-file", "--batch"),
            cwd=copy,
            env=dict(environment),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        self.close()

    def read(self, identifier: str) -> bytes:
        stream_in, stream_out = self._process.stdin, self._process.stdout
        if stream_in is None or stream_out is None:
            raise HistoryUnreadable
        stream_in.write(identifier.encode("ascii") + b"\n")
        stream_in.flush()
        header = stream_out.readline().split()
        if len(header) != 3 or header[1] != b"blob":
            raise HistoryUnreadable
        content = stream_out.read(int(header[2]))
        stream_out.read(1)
        return content

    def close(self) -> None:
        if self._process.stdin is not None:
            self._process.stdin.close()
        self._process.wait()


def document_text(path: bytes, content: bytes) -> str | None:
    """Return the text of a file that factai reads as a document; None for any other."""
    found = Content(
        size=len(content),
        git_id="",
        fingerprint=hashlib.sha256(content).hexdigest(),
        head=content[:HEAD_BYTES],
        data=content if len(content) <= LARGEST_DOCUMENT_BYTES else None,
    )
    judged = judge(path, found)
    return judged.text if isinstance(judged, Text) else None


def _git(environment: Mapping[str, str], folder: Path, *arguments: str) -> bytes:
    done = subprocess.run(  # noqa: S603 - a list of arguments, no shell
        (*GIT, *arguments),
        cwd=folder,
        env=dict(environment),
        capture_output=True,
        check=False,
    )
    if done.returncode != 0:
        raise HistoryUnreadable
    return done.stdout
