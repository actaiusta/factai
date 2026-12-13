"""Tests of reading the working folder: what is there, never what a link points to."""

import hashlib
import os
from pathlib import Path
from typing import Any

import pytest

from factai.corpus import WorkingFileUnreadable
from factai.corpus.working import (
    HEAD_BYTES,
    LARGEST_DOCUMENT_BYTES,
    Content,
    Folder,
    Link,
    Missing,
    NotAFile,
    WorkingFolder,
)

OUTSIDE_TEXT = b"the text of a file outside the repository"


@pytest.fixture
def root(tmp_path: Path) -> Path:
    folder = tmp_path / "repository"
    folder.mkdir()
    return folder


@pytest.fixture
def outside(tmp_path: Path) -> Path:
    file = tmp_path / "outside-file-7d2e.txt"
    file.write_bytes(OUTSIDE_TEXT)
    return file


def read(root: Path, path: bytes, object_format: str = "sha1") -> Any:
    with WorkingFolder(root, object_format) as folder:
        return folder.read(path)


def test_file_is_read_with_the_names_git_and_factai_give_its_bytes(root: Path) -> None:
    content = b"line one\r\nline two\n"
    (root / "notes.txt").write_bytes(content)

    found = read(root, b"notes.txt")

    # What `git hash-object` prints for these bytes, taken as they are.
    assert found == Content(
        size=len(content),
        git_id=hashlib.sha1(b"blob 19\0" + content).hexdigest(),  # noqa: S324
        fingerprint=hashlib.sha256(content).hexdigest(),
        head=content,
        data=content,
    )


@pytest.mark.parametrize("object_format", ["sha1", "sha256"])
def test_name_of_the_bytes_is_the_one_git_computes(
    new_checkout: Any, object_format: str
) -> None:
    checkout = new_checkout(f"--object-format={object_format}")
    file = checkout.write("data/table.csv", "a,b\r\n1,2\r\n")
    by_git = checkout.git("hash-object", "--no-filters", str(file)).decode().strip()

    found = read(checkout.root, b"data/table.csv", object_format)

    assert found.git_id == by_git


def test_link_is_not_followed_and_what_it_points_to_is_not_opened(
    root: Path, outside: Path, opened_files: list[object]
) -> None:
    (root / "link.txt").symlink_to(outside)

    found = read(root, b"link.txt")

    assert found == Link(os.fsencode(outside))
    assert not any("outside-file" in os.fsdecode(str(path)) for path in opened_files)


def test_file_behind_a_linked_folder_is_not_read(
    root: Path, outside: Path, opened_files: list[object]
) -> None:
    """The path is inside the repository; the file it leads to is not."""
    (root / "vendor").symlink_to(outside.parent)

    found = read(root, b"vendor/" + outside.name.encode())
    deeper = read(root, b"vendor/repository/anything.txt")

    assert (found, deeper) == (NotAFile(), NotAFile())
    assert not any("outside-file" in os.fsdecode(str(path)) for path in opened_files)


@pytest.mark.parametrize(
    "path",
    [
        b"../outside-file-7d2e.txt",
        b"a/../../outside-file-7d2e.txt",
        b"a//b",
        b"./a",
        b"",
    ],
)
def test_path_that_is_not_one_of_the_repository_is_not_read(
    root: Path, outside: Path, path: bytes
) -> None:
    (root / "a").mkdir()

    assert read(root, path) == NotAFile()


def test_what_is_not_a_file_is_told_apart_without_waiting_on_it(root: Path) -> None:
    """Opening a pipe that nobody writes to would wait forever."""
    os.mkfifo(root / "pipe")
    (root / "folder").mkdir()
    (root / "file").write_bytes(b"x")

    with WorkingFolder(root, "sha1") as folder:
        found = [
            folder.read(path)
            for path in (b"pipe", b"folder", b"absent", b"absent/below", b"file/below")
        ]

    assert found == [NotAFile(), Folder(), Missing(), Missing(), Missing()]


def test_file_larger_than_a_document_is_measured_and_not_kept(root: Path) -> None:
    content = b"0123456789abcdef" * (LARGEST_DOCUMENT_BYTES // 16) + b"!"
    (root / "large.bin").write_bytes(content)
    (root / "largest-kept.txt").write_bytes(content[:-1])

    large = read(root, b"large.bin")
    kept = read(root, b"largest-kept.txt")

    assert large.data is None
    assert large.size == LARGEST_DOCUMENT_BYTES + 1
    assert large.head == content[:HEAD_BYTES]
    header = b"blob %d\0" % len(content)
    assert large.git_id == hashlib.sha1(header + content).hexdigest()  # noqa: S324
    assert large.fingerprint == hashlib.sha256(content).hexdigest()
    assert kept.data == content[:-1]


def test_file_the_user_may_not_open_stops_the_reading_with_its_path(root: Path) -> None:
    if os.getuid() == 0:
        pytest.skip("the administrator may open every file")
    (root / "private.txt").write_bytes(b"x")
    (root / "private.txt").chmod(0)

    with pytest.raises(WorkingFileUnreadable) as failed:
        read(root, b"private.txt")

    assert failed.value.path == b"private.txt"


def test_folders_stay_open_only_along_the_path_being_read(root: Path) -> None:
    """A repository has more folders than a process may keep open."""
    paths = []
    for first in range(12):
        for second in range(12):
            folder = root / f"f{first:02}" / f"g{second:02}"
            folder.mkdir(parents=True)
            (folder / "file.txt").write_bytes(b"x")
            paths.append(f"f{first:02}/g{second:02}/file.txt".encode())
    descriptors = Path("/dev/fd")
    most = 0

    with WorkingFolder(root, "sha1") as working:
        before = len(list(descriptors.iterdir()))
        for path in sorted(paths):
            assert isinstance(working.read(path), Content)
            most = max(most, len(list(descriptors.iterdir())) - before)
    after = len(list(descriptors.iterdir()))

    assert most <= 2
    assert after == before - 1
