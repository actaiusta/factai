"""Tests of the identity of a state: what counts as a change, and what the fingerprint is taken on."""

import hashlib
from dataclasses import replace

import pytest

from factai.corpus import (
    Document,
    Exclusion,
    NonDocument,
    NotDocument,
    PathStatus,
    State,
    derived_identifier,
    fingerprint_of,
    structure_fingerprint,
)
from factai.corpus.identity import (
    path_status,
    rules_fingerprint,
    state_identifier,
    uncommitted_fingerprint,
)
from factai.corpus.listing import Committed
from factai.corpus.working import Content, Folder, Found, Link, Missing, NotAFile

ID_OF_CONTENT = "a" * 40
# What git names the link with: the blob of the path it points to.
TARGET = b"../shared/config.toml"
ID_OF_TARGET = hashlib.sha1(b"blob 21\0" + TARGET).hexdigest()  # noqa: S324


def content(git_id: str = ID_OF_CONTENT) -> Content:
    return Content(
        size=3, git_id=git_id, fingerprint="f" * 64, head=b"abc", data=b"abc"
    )


@pytest.mark.parametrize(
    ("committed", "found", "status"),
    [
        (Committed("100644", ID_OF_CONTENT), content(), None),
        (Committed("100755", ID_OF_CONTENT), content(), None),
        (Committed("100644", "b" * 40), content(), PathStatus.MODIFIED),
        (Committed("100644", ID_OF_CONTENT), Missing(), PathStatus.DELETED),
        (None, content(), PathStatus.ADDED),
        # A link: compared by where it points, never followed.
        (Committed("120000", ID_OF_TARGET), Link(TARGET), None),
        (Committed("120000", ID_OF_TARGET), Link(b"/etc/passwd"), PathStatus.MODIFIED),
        (None, Link(TARGET), PathStatus.ADDED),
        # A change of kind is a change, whatever the bytes.
        (Committed("120000", ID_OF_CONTENT), content(), PathStatus.MODIFIED),
        (Committed("100644", ID_OF_TARGET), Link(TARGET), PathStatus.MODIFIED),
        (Committed("160000", ID_OF_CONTENT), content(), PathStatus.MODIFIED),
        (Committed("100644", ID_OF_CONTENT), NotAFile(), PathStatus.MODIFIED),
        # A submodule is a folder factai does not look into.
        (Committed("160000", "c" * 40), Folder(), None),
        (Committed("160000", "c" * 40), Missing(), PathStatus.DELETED),
        (Committed("100644", ID_OF_CONTENT), Folder(), PathStatus.DELETED),
        (None, Folder(), PathStatus.ADDED),
        (None, NotAFile(), PathStatus.ADDED),
    ],
)
def test_path_differs_from_the_commit_by_what_is_in_the_working_folder(
    committed: Committed | None, found: Found, status: PathStatus | None
) -> None:
    assert path_status(committed, found, "sha1") is status


def test_fingerprint_of_the_changes_is_taken_on_their_list_in_the_order_of_the_paths() -> (
    None
):
    """The list is written here by hand, as RFC 8785 writes it."""
    changes = [
        (b"src/b.py", PathStatus.MODIFIED, "1" * 64),
        (b"notes.md", PathStatus.ADDED, "not readable"),
        (b"old.txt", PathStatus.DELETED, None),
        (b"logo.svg", PathStatus.ADDED, "not_for_reading"),
    ]
    written = (
        '[["logo.svg","added","not_for_reading"],["notes.md","added","not readable"],'
        '["old.txt","deleted",null],["src/b.py","modified","' + "1" * 64 + '"]]'
    )

    assert (
        uncommitted_fingerprint(changes) == hashlib.sha256(written.encode()).hexdigest()
    )
    assert uncommitted_fingerprint(reversed(changes)) == uncommitted_fingerprint(
        changes
    )


def test_no_change_gives_no_fingerprint_and_the_state_is_its_commit() -> None:
    revision = "611c6162cbc4" + "0" * 28

    assert uncommitted_fingerprint([]) is None
    assert state_identifier(revision, None) == revision
    assert state_identifier(revision, "9d0c" * 16) == f"{revision}+{'9d0c' * 16}"


def test_path_that_is_not_utf8_enters_the_fingerprint_with_its_odd_bytes_written_out() -> (
    None
):
    """Such a file is not a document, and its change is still a change of the state."""
    changes = [
        (b"caf\xe9.txt", PathStatus.ADDED, "unsupported_path"),
        (b"caf\xc3\xa9.txt", PathStatus.ADDED, "binary"),
    ]
    # In the order of the bytes: 0xc3 comes before 0xe9.
    written = (
        '[["café.txt","added","binary"],["caf\\\\xe9.txt","added","unsupported_path"]]'
    )

    assert (
        uncommitted_fingerprint(changes) == hashlib.sha256(written.encode()).hexdigest()
    )


def test_fingerprint_of_the_rules_keeps_the_place_of_those_not_written_yet() -> None:
    written = b'{"included":2,"team":null,"user":null}'

    assert rules_fingerprint() == hashlib.sha256(written).hexdigest()


def test_identifier_is_a_prefix_and_the_start_of_the_fingerprint_of_an_object() -> None:
    """Keys are written in order and without spaces, whatever the order they are given in."""
    described = {
        "state": "s",
        "lens": {"name": "investigate", "version": "0.1.0"},
        "n": 3,
    }
    written = b'{"lens":{"name":"investigate","version":"0.1.0"},"n":3,"state":"s"}'
    fingerprint = hashlib.sha256(written).hexdigest()

    assert fingerprint_of(described) == fingerprint
    assert derived_identifier("O-", described) == f"O-{fingerprint[:12]}"


def document(path: str, hidden: str | None = "1" * 64, **changes: object) -> Document:
    made = Document(
        path=path,
        bytes_fingerprint="b" * 64,
        status=None,
        exclusion=None,
        format="text",
        format_reason=None,
        readable=True,
        obscured_fingerprint=hidden,
        producer="text/1",
        rules_fingerprint="r" * 64,
    )
    return replace(made, **changes)  # type: ignore[arg-type]


def state(*documents: Document) -> State:
    binary = NonDocument(b"logo.png", NotDocument.BINARY, None)
    return State("a" * 40, "a" * 40, None, "sha1", documents, (binary,), ())


def test_structure_of_a_state_is_what_is_read_of_each_of_its_documents() -> None:
    """The same commit read by another version of factai is another structure."""
    read = state(
        document("a.txt"),
        document("b.txt", hidden=None, readable=False),
        document("c.lock", hidden=None, readable=False, exclusion=Exclusion.LOCKFILE),
    )
    listed = [["a.txt", "1" * 64], ["b.txt", "not readable"], ["c.lock", "lockfile"]]
    others = [
        state(document("a.txt", hidden="2" * 64), *read.documents[1:]),
        state(read.documents[0], document("b.txt"), read.documents[2]),
        state(*read.documents[:2]),
        state(*read.documents, document("d.txt")),
    ]
    # How a document was made does not count when what is read of it is the same.
    same = state(
        document(
            "a.txt",
            producer="text/2",
            bytes_fingerprint="c" * 64,
            status=PathStatus.MODIFIED,
        ),
        *read.documents[1:],
    )

    assert structure_fingerprint(read) == fingerprint_of(listed)
    assert structure_fingerprint(same) == structure_fingerprint(read)
    assert len({structure_fingerprint(one) for one in (read, *others)}) == 5
