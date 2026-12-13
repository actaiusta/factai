"""Names written on the command line: never read as patterns, and candidates shown safely."""

from typing import Any

import pytest

from factai import knowledge

FILES = {
    "src/app.py": "def run():\n    return 1\n",
    "src/tool.py": "def run():\n    return 2\n",
}


@pytest.mark.parametrize(
    "written",
    ["%", "_", "*", ".*", "?", "[a-z]*", "run%", "F-____#1", "F-%%%%#1", "F-abc#1"],
)
def test_characters_of_a_pattern_name_no_unit(
    indexing: Any, factai: Any, written: str
) -> None:
    indexing(FILES)

    ran = factai("show", written)

    assert ran.code == 1
    assert ran.err.startswith("factai: no unit of the state has a key that ends so.")
    assert "main:" not in ran.err


def test_unit_named_by_many_keys_lists_twenty_whole_keys_then_an_ellipsis(
    indexing: Any, factai: Any
) -> None:
    indexing(
        {
            f"src/tool_{number:02}.py": "def run():\n    return 1\n"
            for number in range(21)
        }
    )

    ran = factai("show", "run")

    assert ran.code == 1
    lines = ran.err.splitlines()
    assert (
        lines[0] == "factai: 21 units have a key that ends so; write one of these keys."
    )
    assert lines[1:21] == [f"  src/tool_{number:02}.py::run" for number in range(20)]
    assert lines[21:] == ["  …"]


def test_candidates_are_written_with_their_characters_escaped(
    indexing: Any, factai: Any
) -> None:
    indexing({"src/a\u202e.py": "def run():\n    return 1\n", **FILES})

    ran = factai("show", "run")

    assert ran.code == 1
    assert "  src/a\\u202e.py::run" in ran.err.splitlines()
    assert "\u202e" not in ran.err


def test_name_of_the_archive_that_no_name_starts_with_is_a_usage_error(
    indexing: Any, factai: Any
) -> None:
    indexing(FILES)

    ran = factai("why", "F-0000#1")

    assert ran.code == 1
    assert ran.err.startswith("factai: no name of the archive starts so.")


def test_names_of_the_archive_that_start_so_are_listed_whole_then_an_ellipsis(
    indexing: Any, factai: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Twenty names of the archive starting alike are too many to make in a test."""
    indexing(FILES)
    listed = tuple(f"F-abcd{number:060x}" for number in range(20))
    monkeypatch.setattr(
        knowledge, "resolve", lambda *_: knowledge.Ambiguous(listed, more=True)
    )

    ran = factai("why", "F-abcd#1")

    assert ran.code == 1
    assert ran.err.splitlines() == [
        "factai: more than one name starts so; write one of these.",
        *(f"  {name}" for name in listed),
        "  …",
    ]


# Latin-1: not UTF-8, so the file is not a document.
LETTER = "Caro cliente, l'ordine è arrivato.\n".encode("latin-1")
NOT_DOCUMENT = "Only documents have units; factai status counts the files that are not."


def with_link(indexing: Any, checkout: Any, files: dict[str, Any]) -> None:
    for path, content in files.items():
        checkout.write(path, content)
    (checkout.root / "link.md").symlink_to("src/app.py")
    indexing({})


@pytest.mark.parametrize(
    ("command", "written"),
    [
        (("show",), "letter.txt"),
        (("show",), "main:letter.txt"),
        (("show",), "old/letter.txt"),
        (("map",), "old/letter.txt"),
        (("ask", "Which?", "--from"), "old/letter.txt"),
    ],
)
def test_a_file_that_is_not_a_document_is_named_as_such(
    indexing: Any, factai: Any, command: tuple[str, ...], written: str
) -> None:
    indexing({**FILES, "old/letter.txt": LETTER})

    ran = factai(*command, written, environment=factai.model_environment)

    assert (ran.code, ran.out) == (1, "")
    assert ran.err.splitlines() == [
        "factai: the file whose path ends so is not a document (binary).",
        NOT_DOCUMENT,
    ]


def test_files_that_are_not_documents_are_counted_with_their_reasons(
    indexing: Any, factai: Any, checkout: Any
) -> None:
    with_link(
        indexing,
        checkout,
        {**FILES, "letter.txt": LETTER, "old/letter.txt": LETTER, "old/link.md": b"\0"},
    )

    letters = factai("show", "letter.txt")
    links = factai("show", "link.md")

    assert (letters.code, links.code) == (1, 1)
    assert letters.err.splitlines()[0] == (
        "factai: 2 files whose path ends so are not documents (binary 2)."
    )
    assert links.err.splitlines() == [
        "factai: 2 files whose path ends so are not documents (binary 1, not_regular 1).",
        NOT_DOCUMENT,
    ]


def test_a_unit_named_so_is_shown_before_a_file_that_is_not_a_document(
    indexing: Any, factai: Any
) -> None:
    indexing({**FILES, "docs/letter.txt": "Dear customer.\n", "old/letter.txt": LETTER})

    ran = factai("show", "letter.txt")

    assert ran.code == 0
    assert ran.out.startswith("docs/letter.txt · ")


def test_the_message_never_holds_the_path_of_the_file(
    indexing: Any, factai: Any
) -> None:
    written = "old/\x1b[31mred.txt"
    indexing({**FILES, written: "red\n"})

    ran = factai("show", written)

    assert ran.code == 1
    assert ran.err.splitlines() == [
        "factai: the file whose path ends so is not a document (unsupported_path).",
        NOT_DOCUMENT,
    ]


@pytest.mark.parametrize("written", ["old/", "etter.txt", "nothing.txt", "\ud800.txt"])
def test_what_names_no_file_keeps_the_message_of_no_unit(
    indexing: Any, factai: Any, written: str
) -> None:
    indexing({**FILES, "old/letter.txt": LETTER})

    ran = factai("show", written)

    assert ran.code == 1
    assert ran.err.startswith("factai: no unit of the state has a key that ends so.")
