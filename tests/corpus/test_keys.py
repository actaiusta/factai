"""Tests of the short ways to write a key: a tail of it that starts where a part starts."""

import pytest

from factai.corpus import abbreviates, path_of, without_source

SEND = "main:src/requests/sessions.py::Session.send"
ROOT = "main:src/requests/sessions.py"


@pytest.mark.parametrize(
    "written",
    [
        SEND,
        "src/requests/sessions.py::Session.send",
        "requests/sessions.py::Session.send",
        "sessions.py::Session.send",
        "Session.send",
        "send",
    ],
)
def test_tail_of_a_key_that_starts_at_a_part_names_its_unit(written: str) -> None:
    assert abbreviates(written, SEND)


@pytest.mark.parametrize(
    "written",
    [
        "",
        "end",
        "ession.send",
        "py::Session.send",
        "s.py::Session.send",
        "equests/sessions.py::Session.send",
        ":Session.send",
        "::Session.send",
        ".send",
        "Session",
        "sessions.py",
        "x" + SEND,
    ],
)
def test_tail_that_starts_inside_a_part_or_is_no_tail_names_nothing(
    written: str,
) -> None:
    assert not abbreviates(written, SEND)


def test_root_of_a_document_is_named_by_a_tail_of_its_path() -> None:
    written = ["sessions.py", "requests/sessions.py", ROOT]

    assert all(abbreviates(one, ROOT) for one in written)
    # The dot of a file name starts no part: only the parts of a name are told by dots.
    assert not abbreviates("py", ROOT)
    assert not abbreviates("c.py", "main:a.b/abc.py")
    assert abbreviates("c.py", "main:a.b/c.py") and not abbreviates(
        "b/c.py", "main:a.b/c.py"
    )


@pytest.mark.parametrize(
    ("key", "written", "names"),
    [
        # A dot inside a label, or inside a name written between quotes, starts no part.
        ("main:a.py::handler[v1.2]~2.run", "run", True),
        ("main:a.py::handler[v1.2]~2.run", "2]~2.run", False),
        ("main:a.py::handler[v1.2]~2.run", "handler[v1.2]~2.run", True),
        ('main:doc.md::["a.b"].c', "c", True),
        ('main:doc.md::["a.b"].c', 'b"].c', False),
        ('main:doc.md::["a.b"].c', '["a.b"].c', True),
        # What is written after a backslash closes nothing.
        ("main:a.py::f[x\\].y].z", "z", True),
        ("main:a.py::f[x\\].y].z", "y].z", False),
        ('main:doc.md::["q\\"].r"].s', "s", True),
        ('main:doc.md::["q\\"].r"].s', 'r"].s', False),
    ],
)
def test_dot_starts_a_part_only_between_two_parts_of_a_name(
    key: str, written: str, names: bool
) -> None:
    assert abbreviates(written, key) is names


@pytest.mark.parametrize(
    ("key", "path", "shown"),
    [
        (SEND, "src/requests/sessions.py", "src/requests/sessions.py::Session.send"),
        (ROOT, "src/requests/sessions.py", "src/requests/sessions.py"),
        # A name may hold the separator of the source: only the first counts.
        ("main:a.md::Notes: main:b", "a.md", "a.md::Notes: main:b"),
    ],
)
def test_key_without_its_source_starts_at_the_path(
    key: str, path: str, shown: str
) -> None:
    assert path_of(key) == path
    assert without_source(key) == shown
