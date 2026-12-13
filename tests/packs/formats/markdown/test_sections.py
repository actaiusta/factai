"""Tests of the sections of a Markdown document, against lists written beside the documents."""

import sys
from importlib import metadata
from pathlib import Path

import pytest

from factai.packs import Kind, Name, Span, Unit, detect, named_units, verify
from factai.packs.formats.markdown import MARKDOWN

CASES = Path(__file__).parent / "cases"
ELLIPSIS = "…"
TOKEN = "ghp_" + "a1B2c3D4e5F6g7H8i9J0" * 2


def units_of(text: str) -> tuple[Unit, ...]:
    tree = MARKDOWN.parse(text)
    verify(tree, len(text), MARKDOWN)
    return named_units(tree, text, detect(text), MARKDOWN)


def names_of(text: str) -> list[str | None]:
    return [unit.name for unit in units_of(text)[1:]]


def texts_of(text: str) -> dict[str | None, str]:
    return {unit.name: text[unit.span.start : unit.span.end] for unit in units_of(text)}


@pytest.mark.parametrize("case", ["headings", "changelog"])
def test_sections_of_a_document_are_those_listed_beside_it(case: str) -> None:
    """Each line of the list: name, subtype, first and last line of the section."""
    text = (CASES / f"{case}.md.txt").read_text()

    listed = [
        f"{unit.name}\t{unit.subtype}\t"
        f"{text.count(chr(10), 0, unit.span.start) + 1}-"
        f"{text.count(chr(10), 0, unit.span.end - 1) + 1}"
        for unit in units_of(text)[1:]
    ]

    assert listed == (CASES / f"{case}.units").read_text().splitlines()


def test_section_goes_from_its_title_to_the_next_title_of_its_level_or_above() -> None:
    text = "before\n# A\nof a\n## B\nof b\n### C\n## D\n# E\nof e"

    assert texts_of(text) == {
        None: text,
        "a": "# A\nof a\n## B\nof b\n### C\n## D\n",
        "b": "## B\nof b\n### C\n",
        "c": "### C\n",
        "d": "## D\n",
        "e": "# E\nof e",
    }


def test_section_contains_the_sections_of_a_lower_level_that_follow_it() -> None:
    """A level that is skipped is not missed: the section is in the nearest one above."""
    units = units_of("### A\n# B\n#### C\n## D\n###### E\n### F\n")

    assert [(unit.name, unit.container) for unit in units[1:]] == [
        ("a", 0),
        ("b", 0),
        ("c", 2),
        ("d", 2),
        ("e", 4),
        ("f", 4),
    ]


def test_title_underlined_starts_its_section_at_its_first_line() -> None:
    text = "intro\n\nTitle on\ntwo lines\n===\nbody\n\n  Other  \n-----\n"

    assert texts_of(text) == {
        None: text,
        "title-on-two-lines": "Title on\ntwo lines\n===\nbody\n\n  Other  \n-----\n",
        "other": "  Other  \n-----\n",
    }


@pytest.mark.parametrize(
    ("line_end", "label"),
    [("\n", "line feeds"), ("\r\n", "both"), ("\r", "carriage returns")],
)
def test_sections_are_where_they_are_written_whatever_ends_the_lines(
    line_end: str, label: str
) -> None:
    """The library counts lines after making their ends alike: positions are of the document."""
    lines = ["intro", "# First ##", "body", "", "Second", "line", "---", "", "## Third"]
    text = line_end.join(lines) + line_end

    assert texts_of(text) == {
        None: text,
        "first": line_end.join(lines[1:]) + line_end,
        "second-line": line_end.join(lines[4:8]) + line_end,
        "third": lines[8] + line_end,
    }


def test_sections_after_characters_the_library_replaces_are_where_they_are_written() -> (
    None
):
    """A null character is read as another one: the positions must not move."""
    text = "a\x00\n# Nu\x00ll \x00 #\n\x00\n## Next\n"

    assert texts_of(text) == {
        None: text,
        "null-": "# Nu\x00ll \x00 #\n\x00\n## Next\n",
        "next": "## Next\n",
    }


def test_only_what_the_library_counts_as_a_line_end_ends_a_line() -> None:
    """Python splits lines at more characters than Markdown does."""
    text = "a\x0bb\x0cc\x1cd\x85e\u2028f\u2029g\n# Title\nbody\n"

    assert texts_of(text) == {None: text, "title": "# Title\nbody\n"}


@pytest.mark.parametrize(
    ("text", "title"),
    [
        ("## # #\n", (3, 4)),
        ("  ## # #\n", (5, 6)),
        ("# Title #\n", (2, 7)),
        ("#\t Title\t\n", (3, 8)),
        ("###\n", (3, 3)),
        ("### ###\n", (3, 3)),
        ("  Title  \n===\n", (2, 7)),
        ("First\r\n  second  \r\n---\r\n", (0, 15)),
        ("\x00\n# \x00a\n", (4, 6)),
        ("---\nkey: 1\n---\n# Title\n", (17, 22)),
    ],
)
def test_format_says_where_the_text_of_a_title_is_written(
    text: str, title: tuple[int, int]
) -> None:
    """The reserved text of a title is hidden by its position: it must be the right one."""
    (section,) = MARKDOWN.parse(text).children

    assert section.name == Name((Span(*title),))


def test_rows_of_a_table_are_not_read_as_an_underlined_title() -> None:
    """Without tables the rows are a paragraph, and the line of signs under it a title."""
    assert names_of("| a |\n|---|\nx\n===\n\na | b\n-- | --\nTitle\n-----\n") == []


@pytest.mark.parametrize(
    ("title", "name"),
    [
        ("## Timeouts", "timeouts"),
        ("## 0.27.2 (27th August, 2024)", "0272-27th-august-2024"),
        ("## Using `Client.send()` now", "using-clientsend-now"),
        ("## *Emphasis*, **strong** and ~~struck~~", "emphasis-strong-and-struck"),
        ('## [Link text](https://example.com/a-b "its title")', "link-text"),
        ("## <kbd>Ctrl</kbd> key", "ctrl-key"),
        ("## <https://example.com/x>", "httpsexamplecomx"),
        ("## AT&amp;T, caf&eacute; and \\*stars\\*", "att-café-and-stars"),
        ("## ![alt text](logo.png) Factai", "-factai"),
        ("## Closed ##", "closed"),
        ("## Closed ##   ", "closed"),
        ("## C# and F#", "c-and-f"),
        ("## Not closed \\##", "not-closed-"),
        ("##\tAfter a tab", "after-a-tab"),
        ("   ### Indented", "indented"),
        ("## snake_case and kebab-case", "snake_case-and-kebab-case"),
        ("## Hash # inside", "hash--inside"),
        ("## `` code with ` inside ``", "code-with--inside"),
        ("Underlined\n===", "underlined"),
        ("  Underlined and indented  \n  ---  ", "underlined-and-indented"),
        ("On two\nlines\n---", "on-two-lines"),
        ("Broken  \nwith spaces\n---", "broken-with-spaces"),
        ("Broken\\\nwith a backslash\n---", "broken-with-a-backslash"),
        ("`code on\ntwo lines`\n===", "code-on-two-lines"),
    ],
)
def test_name_is_the_anchor_of_the_text_of_the_title_without_its_markup(
    title: str, name: str
) -> None:
    """Plain text and inline code, a space for a line break; images and tags have no text."""
    assert names_of(f"{title}\n\nbody\n") == [name]


@pytest.mark.parametrize(
    ("title", "name"),
    [
        ("## [Fixed][unreleased-fixed]", "fixed"),
        ("## [Collapsed][]", "collapsed"),
        ("## [1.2.0] - 2024-01-01", "120---2024-01-01"),
        ("## ![logo][image] Factai", "-factai"),
    ],
)
def test_reference_link_in_a_title_is_a_link_wherever_its_label_is_defined(
    title: str, name: str
) -> None:
    """A title is read alone, away from the lines that define the labels of the document."""
    assert names_of(f"{title}\n") == [name]
    assert names_of(f"{title}\n\n[unreleased-fixed]: /a\n[image]: /b.png\n") == [name]


@pytest.mark.parametrize(
    "title", ["#", "## ", "### ###", "## ???", "## <br>", "## ![only an image](a.png)"]
)
def test_title_without_text_gives_a_section_without_a_name(title: str) -> None:
    assert names_of(f"{title}\n## Named\n{title}\n") == ["~1", "named", "~2"]


def test_reserved_text_of_a_title_is_one_ellipsis_in_the_name_of_its_section() -> None:
    """A name is written in the prompt and in the archive: a token in a title must not be."""
    text = (
        f"# Rotate the token {TOKEN}\n"
        f"## Inline `{TOKEN}` code\n"
        f"## [Link](https://user:{TOKEN}@example.com/) with credentials\n"
        f"{TOKEN}\n===\n"
    )

    names = names_of(text)

    assert names == [
        f"rotate-the-token-{ELLIPSIS}",
        f"inline-{ELLIPSIS}-code",
        "link-with-credentials",
        ELLIPSIS,
    ]


def test_markup_broken_by_reserved_text_brings_none_of_it_into_a_name() -> None:
    """The reserved stretch covers the sign that closes the code: the title is read without."""
    text = f"## Key `password = {TOKEN}` rest\n## Key `password = {TOKEN}\n"

    names = names_of(text)

    assert all(TOKEN[:8] not in name for name in names if name)
    assert names == [f"key-password--{ELLIPSIS}-rest", f"key-password--{ELLIPSIS}"]


@pytest.mark.parametrize(
    ("front_matter", "label"),
    [
        ("---\ntitle: Guide\n---\n", "closed by hyphens"),
        ("---\ntitle: Guide\n...\n", "closed by dots"),
        ("--- \t\ntitle: Guide\n---  \n", "spaces after the signs"),
        ("---\r\ntitle: Guide\r\n---\r\n", "other line ends"),
        ("---\n---\n", "empty"),
        ("---\n# not a title\n\ntitle\n=====\n---\n", "with lines that read as titles"),
        ("---\ntitle: Guide\n---", "at the end of the document"),
    ],
)
def test_front_matter_is_not_read_as_markdown(front_matter: str, label: str) -> None:
    """Read as Markdown, its last line would make a title of the line before it."""
    assert texts_of(front_matter) == {None: front_matter}

    text = f"{front_matter}\n# Guide\nbody\n"
    assert texts_of(text) == {None: text, "guide": "# Guide\nbody\n"}


@pytest.mark.parametrize(
    ("text", "names"),
    [
        ("---\ntitle: Guide\n\n# A\n", ["a"]),
        ("\n---\ntitle: Guide\n---\n# A\n", ["title-guide", "a"]),
        (" ---\ntitle: Guide\n---\n# A\n", ["title-guide", "a"]),
        ("----\ntitle: Guide\n---\n# A\n", ["title-guide", "a"]),
        ("---x\ntitle: Guide\n---\n# A\n", ["---x-title-guide", "a"]),
        ("---\ntitle: Guide\n ---\n# A\n", ["title-guide", "a"]),
        ("---\nx\n....\ny\n---\n# A\n", ["a"]),
        ("---\n# A\n--- x\n# B\n", ["a", "b"]),
        ("---\n# X\n...\n# A\n", ["a"]),
        ("---\nx\n---\n# A\n\n---\n", ["a"]),
        ("---\nx\n...\n===\n# A\n", ["a"]),
    ],
)
def test_front_matter_is_only_from_a_first_line_of_three_hyphens_to_one_that_closes_it(
    text: str, names: list[str]
) -> None:
    assert names_of(text) == names


def test_only_a_title_that_is_not_inside_another_block_starts_a_section() -> None:
    """A section started inside a quote would end outside it."""
    text = (
        "# Top\n\n> ## Quoted\n> text\n\n- ## Listed\n\n  Under\n  ---\n\n"
        "1. item\n\n   ### Deeper\n\nafter\n\n## Real\n"
    )

    assert names_of(text) == ["top", "real"]


def test_kind_of_every_unit_is_section() -> None:
    assert MARKDOWN.subtypes == {"markdown": Kind.SECTION, "heading": Kind.SECTION}
    assert [unit.subtype for unit in units_of("# A\n## B\n")] == [
        "markdown",
        "heading",
        "heading",
    ]


def test_tree_is_said_to_depend_on_the_interpreter_and_on_the_library_installed() -> (
    None
):
    """Names use the character tables of the interpreter; titles are found by the library."""
    interpreter = f"python{sys.version_info.major}.{sys.version_info.minor}"
    library = f"markdown-it-py{metadata.version('markdown-it-py')}"

    assert MARKDOWN.producer == f"markdown/1 {interpreter} {library}"
