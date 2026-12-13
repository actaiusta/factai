"""Tests of the texts of the archive, each kept once under its fingerprint."""

import errno
import os
import stat
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
import zstandard

from factai.store import (
    ArchiveFolderRefused,
    StoredTextDamaged,
    StoredTexts,
    TextDamage,
    text_fingerprint,
)
from factai.store.folders import OwnedFolder, open_archive_folder

TEXT = "def rebuild_auth(self, prepared_request, response):\n    ...\n" * 40


@pytest.fixture
def blobs(tmp_path: Path) -> Iterator[OwnedFolder]:
    archive = open_archive_folder(
        Path("/home/anna/project/.git"),
        environment={"XDG_DATA_HOME": str(tmp_path / "data")},
        home=Path("/nonexistent"),
        user_id=os.getuid(),
    )
    with archive, archive.subfolder("blobs") as folder:
        yield folder


@pytest.fixture
def texts(blobs: OwnedFolder) -> StoredTexts:
    return StoredTexts(blobs)


def file_of(blobs: OwnedFolder, fingerprint: str) -> Path:
    return blobs.path / fingerprint[:2] / fingerprint[2:]


def compressed(content: bytes) -> bytes:
    return zstandard.ZstdCompressor().compress(content)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "perché\n",
            "f41e6ff53c7257b6e9e36d74489f66a2788fc00609f9d094412b8b1fafe78834",
        ),
        ("a\n", "87428fc522803d31065e7bce3cf03fe475096631e5e07bbd7a0fde60c4cf25c7"),
        ("a\r\n", "8e4621379786ef42a4fec155cd525c291dd7db3c1fde3478522f4f61c03fd1bd"),
    ],
)
def test_fingerprint_of_a_known_text_never_changes(text: str, expected: str) -> None:
    """Fingerprints name what is kept and enter every identity: line endings count."""
    assert text_fingerprint(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "",
        "token = ‹reserved: secret value #1›\n",
        "first\r\nsecond\rthird without an end of line",
        "\ufeffa mark at the start is kept",
        "a null \x00 inside",
        "0123456789abcdef" * 65536,
    ],
    ids=["empty", "placeholder", "line endings", "mark", "null", "one mebibyte"],
)
def test_text_is_read_back_as_it_was_added(texts: StoredTexts, text: str) -> None:
    fingerprint = texts.add(text)

    assert fingerprint == text_fingerprint(text)
    assert texts.read(fingerprint) == text


def test_text_is_kept_compressed_in_a_file_named_by_its_fingerprint(
    blobs: OwnedFolder, texts: StoredTexts
) -> None:
    """The layout is what a later version must still find: two digits, then the rest."""
    fingerprint = texts.add(TEXT)
    file = file_of(blobs, fingerprint)

    assert zstandard.ZstdDecompressor().decompress(file.read_bytes()) == TEXT.encode()
    assert len(file.read_bytes()) < len(TEXT.encode()) // 10
    assert [entry.name for entry in file.parent.iterdir()] == [fingerprint[2:]]
    assert stat.S_IMODE(file.stat().st_mode) == 0o600
    assert stat.S_IMODE(file.parent.stat().st_mode) == 0o700


def test_text_already_kept_is_not_written_again(
    blobs: OwnedFolder, texts: StoredTexts
) -> None:
    file = file_of(blobs, texts.add(TEXT))
    before = file.stat()

    texts.add(TEXT)

    after = file.stat()
    assert (after.st_ino, after.st_mtime_ns) == (before.st_ino, before.st_mtime_ns)


def test_interrupted_write_leaves_neither_the_text_nor_a_temporary_file(
    blobs: OwnedFolder, texts: StoredTexts, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A text appears under its name only whole: the last step of a write is the rename."""

    def no_space(*arguments: object, **options: object) -> None:
        raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))

    monkeypatch.setattr(os, "rename", no_space)

    with pytest.raises(OSError, match=os.strerror(errno.ENOSPC)):
        texts.add(TEXT)

    monkeypatch.undo()
    assert list(file_of(blobs, text_fingerprint(TEXT)).parent.iterdir()) == []
    with pytest.raises(StoredTextDamaged):
        texts.read(text_fingerprint(TEXT))


def remove(file: Path) -> None:
    file.unlink()


def truncate(file: Path) -> None:
    file.write_bytes(file.read_bytes()[: file.stat().st_size // 2])


def empty(file: Path) -> None:
    file.write_bytes(b"")


def overwrite_with_plain_text(file: Path) -> None:
    file.write_bytes(TEXT.encode())


def overwrite_with_bytes_that_are_not_text(file: Path) -> None:
    file.write_bytes(compressed(b"\xff\xfe\xfd"))


def overwrite_with_another_text(file: Path) -> None:
    file.write_bytes(compressed(b"another text"))


@pytest.mark.parametrize(
    ("damage", "expected"),
    [
        (remove, TextDamage.MISSING),
        (truncate, TextDamage.UNREADABLE),
        (empty, TextDamage.UNREADABLE),
        (overwrite_with_plain_text, TextDamage.UNREADABLE),
        (overwrite_with_bytes_that_are_not_text, TextDamage.UNREADABLE),
        (overwrite_with_another_text, TextDamage.ALTERED),
    ],
)
def test_damaged_text_is_reported_and_never_returned(
    blobs: OwnedFolder,
    texts: StoredTexts,
    damage: Callable[[Path], None],
    expected: TextDamage,
) -> None:
    fingerprint = texts.add(TEXT)
    damage(file_of(blobs, fingerprint))

    with pytest.raises(StoredTextDamaged) as caught:
        texts.read(fingerprint)

    assert (caught.value.fingerprint, caught.value.damage) == (fingerprint, expected)


def test_error_for_bytes_that_are_not_text_does_not_carry_them(
    blobs: OwnedFolder, texts: StoredTexts
) -> None:
    """An error may end in a log, and what the archive holds must not follow it there."""
    fingerprint = texts.add(TEXT)
    overwrite_with_bytes_that_are_not_text(file_of(blobs, fingerprint))

    with pytest.raises(StoredTextDamaged) as caught:
        texts.read(fingerprint)

    assert caught.value.__cause__ is None
    assert caught.value.__suppress_context__


def test_reading_a_text_never_kept_creates_nothing(
    blobs: OwnedFolder, texts: StoredTexts
) -> None:
    with pytest.raises(StoredTextDamaged) as caught:
        texts.read(text_fingerprint("never kept"))

    assert caught.value.damage is TextDamage.MISSING
    assert list(blobs.path.iterdir()) == []


@pytest.mark.parametrize(
    "name",
    [
        "",
        "3f",
        "3f/" + "a" * 61,
        "../" + "a" * 61,
        "A" * 64,
        "g" * 64,
        "a" * 65,
        "a" * 64 + "\n",
    ],
)
def test_reading_refuses_a_name_that_is_not_a_fingerprint(
    blobs: OwnedFolder, texts: StoredTexts, name: str
) -> None:
    """The name becomes a path: only 64 lowercase hexadecimal digits may get there."""
    with pytest.raises(ValueError, match="fingerprint"):
        texts.read(name)

    assert list(blobs.path.iterdir()) == []


def test_text_is_not_written_through_a_link_in_place_of_its_folder(
    tmp_path: Path, blobs: OwnedFolder, texts: StoredTexts
) -> None:
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir(mode=0o700)
    fingerprint = text_fingerprint(TEXT)
    (blobs.path / fingerprint[:2]).symlink_to(elsewhere, target_is_directory=True)

    with pytest.raises(ArchiveFolderRefused):
        texts.add(TEXT)

    assert list(elsewhere.iterdir()) == []
