"""`factai show`: a unit of the state with its text and the lines of the document."""

import json
from typing import Any

import pytest

UNENDED_KEY = (
    "# Notes\n\n-----BEGIN PRIVATE KEY-----\n"
    "MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQC7VJTUt9Us8cKj\n\n"
    "## Later\n\nMore text.\n"
)
# Eight lines before the method, so that its numbers have one and two digits.
CODE = "\n" * 6 + "class Session:\n\n    def send(self):\n        return 1\n"
FILES = {"src/app.py": CODE, "notes.md": "# Notes\n\nThe cache is cleared.\n"}


def test_unit_has_its_header_then_its_lines_numbered_as_in_the_document(
    indexing: Any, factai: Any
) -> None:
    indexing(FILES)

    ran = factai("show", "Session.send")

    header, *lines = ran.out.splitlines()
    fields = header.split(" · ")
    assert fields[:4] == [
        "src/app.py::Session.send",
        "callable/method",
        "full",
        "lines 9-10",
    ]
    assert fields[4].startswith("fp ") and len(fields[4]) == len("fp ") + 12
    assert fields[5].endswith(" tokens")
    # The first line keeps its column; the numbers are aligned on the right.
    assert lines == ["   9      def send(self):", "  10          return 1"]


def test_lines_option_shows_the_first_lines_then_says_there_are_more(
    indexing: Any, factai: Any
) -> None:
    indexing(FILES)

    console = factai("show", "Session.send", "--lines", "1").out
    unit = json.loads(
        factai("show", "Session.send", "--lines", "1", "--format", "json").out
    )

    # The numbers are as wide as the widest shown.
    assert console.splitlines()[1:] == ["  9      def send(self):", "  …"]
    assert unit["data"]["unit"]["text"] == "def send(self):\n"
    assert unit["data"]["unit"]["lines_not_shown"] == 1


@pytest.mark.parametrize(
    ("written", "header", "reason"),
    [
        (
            "poetry.lock",
            "poetry.lock · text/text · full · excluded (lockfile)",
            "lockfile",
        ),
        # A section inside a key that does not end: all its text is reserved.
        (
            "notes.md::…",
            "notes.md::… · section/heading · full · lines 6-8 · unavailable (reserved)",
            "reserved",
        ),
    ],
)
def test_unit_without_text_has_its_outcome_and_ends_with_code_0(
    indexing: Any, factai: Any, written: str, header: str, reason: str
) -> None:
    indexing({"poetry.lock": "[[package]]\n", "notes.md": UNENDED_KEY})

    console = factai("show", written)
    unit = json.loads(factai("show", written, "--format", "json").out)["data"]["unit"]

    assert console.code == 0
    assert console.out == header + "\n"
    assert unit["outcome"] == header.rsplit(" ", 2)[1]
    assert unit["reason"] == reason
    assert unit["fingerprint"] is unit["tokens"] is unit["text"] is None


@pytest.mark.parametrize("written", ["F-0000#1", "F-0000", "A-0000.1", "O-0000"])
def test_name_of_the_archive_is_no_unit_and_show_says_what_it_takes(
    indexing: Any, factai: Any, written: str
) -> None:
    """Refused by its form: whether the archive has such a name does not matter."""
    indexing(FILES)

    ran = factai("show", written)

    assert (ran.code, ran.out) == (1, "")
    assert ran.err.splitlines() == [
        "factai: show takes a unit, by the end of its key.",
        "See factai show --help.",
    ]


def test_whole_key_names_the_document_at_the_root_beside_a_namesake_below(
    indexing: Any, factai: Any
) -> None:
    indexing({"README.md": "# Project\n", "docs/README.md": "# Documentation\n"})

    ran = factai("show", "README.md")

    assert ran.code == 0
    assert ran.out.splitlines()[0].startswith("README.md · section/markdown · full")


@pytest.mark.parametrize("written", ["docs", "docs/", "."])
def test_folder_is_no_unit_to_show(indexing: Any, factai: Any, written: str) -> None:
    """Refused even where a section has the same name: a folder is a name too."""
    indexing({"README.md": "# Project\n\n## Docs\n\nIn docs.\n", "docs/a.md": "# A\n"})

    ran = factai("show", written)

    assert (ran.code, ran.out) == (1, "")
    assert ran.err.splitlines() == [
        "factai: a folder is not a unit to show or read.",
        "List it with factai map.",
    ]
