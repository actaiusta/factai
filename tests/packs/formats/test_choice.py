"""Tests of the choice of the format of a document, and of what every format must give."""

from itertools import combinations

import pytest

from factai.packs import FORMATS, TEXT, Format, Span, format_of, verify


@pytest.mark.parametrize(
    ("path", "first_line", "name"),
    [
        ("src/app.py", "import os", "python"),
        ("stubs/app.pyi", "", "python"),
        ("SETUP.PY", "", "python"),
        ("docs/conf.backup.py", "", "python"),
        ("bin/serve", "#!/usr/bin/env python3", "python"),
        ("bin/serve", "#!/usr/bin/python", "python"),
        ("bin/serve.run", "#! /opt/python3.12/bin/python -u", "python"),
        ("bin/serve", "#!/bin/sh", "text"),
        ("bin/serve", "# python", "text"),
        ("bin/serve", " #!/usr/bin/env python", "text"),
        ("bin/serve", "", "text"),
        ("notes.txt", "#!/usr/bin/env python", "python"),
        ("py", "", "text"),
        (".py", "", "text"),
        ("src/.py", "", "text"),
        ("app.py.orig", "", "text"),
        ("app.py/README", "", "text"),
        ("app.pyc", "", "text"),
        ("app.py.", "", "text"),
        ("a.b/c", "", "text"),
        ("Makefile", "all: build", "text"),
        ("README.md", "# Factai", "markdown"),
        ("docs/guide.markdown", "", "markdown"),
        ("CHANGELOG.MD", "", "markdown"),
        ("notes.mdown", "", "text"),
        ("notes.md.bak", "", "text"),
        (".md", "", "text"),
    ],
)
def test_format_is_chosen_by_the_ending_of_the_name_then_by_the_first_line(
    path: str, first_line: str, name: str
) -> None:
    assert format_of(path, first_line).name == name


def test_ending_of_the_name_decides_before_the_first_line() -> None:
    """A stub of a script is still what its name says."""
    assert format_of("run.pyi", "#!/bin/sh").name == "python"
    assert format_of("run.md", "#!/usr/bin/env python").name == "markdown"


def test_no_two_formats_claim_the_same_documents() -> None:
    """With two, which one reads a document would depend on the order they are listed in."""
    for one, other in combinations(FORMATS, 2):
        assert one.name != other.name
        assert one.extensions.isdisjoint(other.extensions)
        assert one.interpreters.isdisjoint(other.interpreters)


def test_plain_text_claims_no_document_and_takes_every_other() -> None:
    assert (TEXT.extensions, TEXT.interpreters) == (frozenset(), frozenset())
    assert TEXT in FORMATS


@pytest.mark.parametrize("one", FORMATS, ids=lambda one: one.name)
@pytest.mark.parametrize(
    "text",
    [
        "",
        "\n",
        "x = 1\n",
        "# Title\n\ntext = '\u00e9'\n",
        "#\n#\n",
        "# One\nx = 1\n## Two\n# Three",
    ],
)
def test_every_format_gives_a_tree_that_keeps_the_rules(one: Format, text: str) -> None:
    tree = one.parse(text)

    verify(tree, len(text), one)
    assert tree.span == Span(0, len(text))


def test_plain_text_is_one_unit_and_its_tree_depends_on_nothing_else() -> None:
    tree = TEXT.parse("any text\n=== END R1\n")

    assert (tree.subtype, tree.children, TEXT.producer) == ("text", (), "text/1")
