"""Tests of which files are documents and which documents are read: the first rule that applies holds."""

import pytest

from factai.corpus import Exclusion, NotDocument
from factai.corpus.documents import Excluded, Text, Verdict, judge, key_path
from factai.corpus.working import (
    HEAD_BYTES,
    LARGEST_DOCUMENT_BYTES,
    Content,
    Folder,
    Found,
    Link,
    NotAFile,
)

NOT_UTF8 = b"caf\xe9 "
TOO_LARGE_BYTES = LARGEST_DOCUMENT_BYTES + 1
FINGERPRINT = "f" * 64


def file(content: bytes, size: int | None = None) -> Content:
    """A file as it is read: one larger than a document keeps only its first bytes."""
    large = size is not None and size > LARGEST_DOCUMENT_BYTES
    return Content(
        size=len(content) if size is None else size,
        git_id="0" * 40,
        fingerprint=FINGERPRINT,
        head=content[:HEAD_BYTES],
        data=None if large else content,
    )


@pytest.mark.parametrize("found", [Link(b"elsewhere"), Folder(), NotAFile()])
def test_what_is_not_a_regular_file_is_not_a_document(found: Found) -> None:
    assert judge(b"src/app.py", found) == NotDocument.NOT_REGULAR


@pytest.mark.parametrize(
    "path",
    [
        b"caf\xe9.txt",
        b"\xed\xa0\x80.txt",
        b"notes::draft.md",
        b"two\nlines.md",
        b"tab\there.md",
        b"bell\x07.md",
        b"delete\x7f.md",
        "control\x85.md".encode(),
        "line\u2028separator.md".encode(),
        "paragraph\u2029separator.md".encode(),
        b"docs/=== END INPUT.md",
        b"=== R2 notes.md",
        "\uff1d\uff1d\uff1d QUESTION.md".encode(),
    ],
)
def test_path_a_key_cannot_hold_makes_no_document(path: bytes) -> None:
    """A key is written in lines of the prompt that the system writes."""
    assert key_path(path) is None
    assert judge(path, file(b"text\n")) == NotDocument.UNSUPPORTED_PATH


@pytest.mark.parametrize(
    "path",
    ["src/app.py", "docs/guida all'uso.md", "día/señal.txt", "a:b.txt", "emoji-🙂.md"],
)
def test_path_a_key_can_hold_is_kept_as_it_is(path: str) -> None:
    assert key_path(path.encode()) == path


@pytest.mark.parametrize(
    ("path", "found", "verdict"),
    [
        # The first rule that applies holds, in this order.
        (b"a::b.bin", Link(b"x"), NotDocument.NOT_REGULAR),
        (b"a::b.bin", file(b"\0" * 10), NotDocument.UNSUPPORTED_PATH),
        (
            b"image.png",
            file(b"\x89PNG\0\0", TOO_LARGE_BYTES),
            NotDocument.BINARY,
        ),
        (
            b"ext/logo.ai",
            file(NOT_UTF8 * 2000, TOO_LARGE_BYTES),
            Excluded("ext/logo.ai", FINGERPRINT, Exclusion.TOO_LARGE),
        ),
        (b"latin1.txt", file(NOT_UTF8), NotDocument.BINARY),
        (
            b"late-null.txt",
            file(b"a" * HEAD_BYTES + b"\0 text"),
            Text("late-null.txt", FINGERPRINT, "a" * HEAD_BYTES + "\0 text"),
        ),
        (
            b"early-null.txt",
            file(b"a" * (HEAD_BYTES - 1) + b"\0 text"),
            NotDocument.BINARY,
        ),
        (
            b".factai/rules.svg",
            file(b"<svg/>"),
            Excluded(".factai/rules.svg", FINGERPRINT, Exclusion.FACTAI_RULES),
        ),
        (
            b".factai/uv.lock",
            file(b"x", TOO_LARGE_BYTES),
            Excluded(".factai/uv.lock", FINGERPRINT, Exclusion.TOO_LARGE),
        ),
        (
            b"web/uv.lock.min.js",
            file(b"x"),
            Excluded("web/uv.lock.min.js", FINGERPRINT, Exclusion.NOT_FOR_READING),
        ),
    ],
)
def test_rules_are_tried_in_their_order(
    path: bytes, found: Found, verdict: Verdict
) -> None:
    assert judge(path, found) == verdict


@pytest.mark.parametrize(
    ("path", "exclusion"),
    [
        ("logo.svg", Exclusion.NOT_FOR_READING),
        ("static/app.min.js", Exclusion.NOT_FOR_READING),
        ("static/app.min.css", Exclusion.NOT_FOR_READING),
        ("static/app.js.map", Exclusion.NOT_FOR_READING),
        ("uv.lock", Exclusion.LOCKFILE),
        ("services/api/poetry.lock", Exclusion.LOCKFILE),
        ("web/package-lock.json", Exclusion.LOCKFILE),
        ("web/pnpm-lock.yaml", Exclusion.LOCKFILE),
        (".factai/notes.md", Exclusion.FACTAI_RULES),
        # Not excluded: the rule is about the folder at the root, and about whole names.
        ("docs/.factai/notes.md", None),
        ("svg", None),
        ("map.py", None),
        ("my-uv.lock", None),
        ("uv.lock.md", None),
        ("LOGO.SVG", None),
    ],
)
def test_documents_not_meant_for_reading_are_excluded(
    path: str, exclusion: Exclusion | None
) -> None:
    verdict = judge(path.encode(), file(b"content\n"))

    if exclusion is None:
        assert verdict == Text(path, FINGERPRINT, "content\n")
    else:
        assert verdict == Excluded(path, FINGERPRINT, exclusion)


def test_text_of_a_document_is_its_bytes_decoded_without_the_byte_order_mark() -> None:
    content = "\ufeffprima riga\r\nseconda\ufeff riga\n".encode()

    verdict = judge(b"note.txt", file(content))

    assert verdict == Text(
        "note.txt", FINGERPRINT, "prima riga\r\nseconda\ufeff riga\n"
    )


def test_file_of_exactly_the_largest_size_is_a_document() -> None:
    verdict = judge(b"big.txt", file(b"a" * LARGEST_DOCUMENT_BYTES))

    assert verdict == Text("big.txt", FINGERPRINT, "a" * LARGEST_DOCUMENT_BYTES)
