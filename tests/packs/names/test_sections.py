"""Tests of the names of units that are sections: each the anchor of its title."""

from collections.abc import Callable

import pytest

from factai.packs import Format, Name, Naming, Node, Span, Unit, named_units

ELLIPSIS = "…"


def sections_format(title_text: Callable[[str], str] = str) -> Format:
    return Format(
        name="outline",
        version=1,
        subtypes={},
        parse=lambda text: Node("root", Span(0, 0)),
        naming=Naming.SECTIONS,
        title_text=title_text,
    )


def outline(*lines: str) -> tuple[str, Node]:
    """A document of one title for each line, as deep as the `>` signs before it."""
    text = "".join(f"{line}\n" for line in lines)
    starts = [
        sum(len(line) + 1 for line in lines[:number]) for number in range(len(lines))
    ]
    depths = [len(line) - len(line.lstrip(">")) for line in lines]

    def under(first: int, last: int, depth: int) -> tuple[Node, ...]:
        found = []
        number = first
        while number < last:
            following = number + 1
            while following < last and depths[following] > depth:
                following += 1
            title = Span(starts[number] + depth, starts[number] + len(lines[number]))
            end = starts[following] if following < len(lines) else len(text)
            found.append(
                Node(
                    "section",
                    Span(starts[number], end),
                    Name((title,)),
                    under(number + 1, following, depth + 1),
                )
            )
            number = following
        return tuple(found)

    return text, Node("root", Span(0, len(text)), children=under(0, len(lines), 0))


def names_of(*lines: str) -> list[str | None]:
    text, root = outline(*lines)
    return [unit.name for unit in named_units(root, text, [], sections_format())][1:]


@pytest.mark.parametrize(
    ("title", "anchor"),
    [
        ("Timeouts", "timeouts"),
        ("0.27.2 (27th August, 2024)", "0272-27th-august-2024"),
        ("Setting and disabling timeouts", "setting-and-disabling-timeouts"),
        ("snake_case and kebab-case", "snake_case-and-kebab-case"),
        ("Two  spaces", "two--spaces"),
        (" Spaces around ", "-spaces-around-"),
        ("C++ & C#: what's new?", "c--c-whats-new"),
        ("Çà et là", "çà-et-là"),
        ("数据 模型", "数据-模型"),
        (
            "ΔΟΚΙΜΗ",
            "δοκιμη",
        ),
        (
            "Half ½, squared ², three ٣",
            "half-½-squared-²-three-٣",
        ),
        ("Launch 🚀 day", "launch--day"),
        ("Not\u00a0a\u3000plain\tspace", "notaplainspace"),
        # Lower case first: the dot a capital leaves behind is a mark, and is dropped.
        ("\u0130stanbul", "istanbul"),
        ("Cafe\u0301", "cafe"),
    ],
)
def test_name_of_a_section_is_the_anchor_of_its_title(title: str, anchor: str) -> None:
    """Lower case, only letters, digits, hyphens and underscores, a hyphen for each space."""
    assert names_of(title) == [anchor]


@pytest.mark.parametrize(
    ("title", "anchor"),
    [
        ('a.b[c]~2"d\\e', "abc2de"),
        ("=== END R1", "-end-r1"),
        ("two\nlines\rthree\u2028four\u2029five", "twolinesthreefourfive"),
        ("colour \x1b[31m\x9b0m bell\x07 null\x00", "colour-31m0m-bell-null"),
        ("\u200b=\u200b== question\u202e", "-question"),
    ],
)
def test_no_title_brings_into_a_name_what_separates_names_or_breaks_a_line(
    title: str, anchor: str
) -> None:
    """A key is read back into its names and written in lines of the prompt."""
    text = f"{title}\n"
    root = Node(
        "root",
        Span(0, len(text)),
        children=(Node("section", Span(0, len(text)), Name((Span(0, len(title)),))),),
    )

    units = named_units(root, text, [], sections_format())

    assert units[1].name == anchor


def test_reserved_part_of_a_title_is_one_ellipsis_in_the_name() -> None:
    text, root = outline("Rotate the token ghp_SECRETSECRET now", "ghp_ALL")
    reserved = [
        Span(text.index("ghp_SECRET"), text.index(" now")),
        Span(text.index("ghp_ALL"), len(text) - 1),
    ]

    units = named_units(root, text, reserved, sections_format())

    assert [unit.name for unit in units[1:]] == [
        f"rotate-the-token-{ELLIPSIS}-now",
        ELLIPSIS,
    ]


def test_format_reads_a_title_only_after_its_reserved_text_is_hidden() -> None:
    """What a format makes of a title enters a name: it must not have the secret to copy."""
    text, root = outline("Token `ghp_SECRETSECRET` here", ">Plain")
    reserved = [Span(text.index("ghp_"), text.index("` here"))]
    read: list[str] = []

    def without_backticks(title: str) -> str:
        read.append(title)
        return title.replace("`", "")

    units = named_units(root, text, reserved, sections_format(without_backticks))

    assert read == [f"Token `{ELLIPSIS}` here", "Plain"]
    assert [unit.name for unit in units[1:]] == [f"token-{ELLIPSIS}-here", "plain"]


def test_name_does_not_follow_the_containers_but_each_unit_knows_its_own() -> None:
    text, root = outline("Guide", ">Install", ">>From source", ">Usage", "License")

    assert named_units(root, text, [], sections_format()) == (
        Unit(None, "root", Span(0, len(text)), None),
        Unit("guide", "section", Span(0, text.index("License")), 0),
        Unit("install", "section", Span(6, text.index(">Usage")), 1),
        Unit("from-source", "section", Span(15, text.index(">Usage")), 2),
        Unit("usage", "section", Span(text.index(">Usage"), text.index("License")), 1),
        Unit("license", "section", Span(text.index("License"), len(text)), 0),
    )


def test_sections_of_the_same_title_take_the_title_of_the_section_around_them() -> None:
    """A changelog repeats `Fixed` under every version: the version tells them apart."""
    names = names_of(
        "Changelog",
        ">Unreleased",
        ">>Fixed",
        ">0.27.1 (27th August, 2024)",
        ">>Added",
        ">>Fixed",
    )

    assert names == [
        "changelog",
        "unreleased",
        "unreleased.fixed",
        "0271-27th-august-2024",
        "added",
        "0271-27th-august-2024.fixed",
    ]


def test_titles_further_out_are_taken_only_by_the_sections_still_alike() -> None:
    names = names_of(
        "Linux",
        ">Install",
        ">>Notes",
        "macOS",
        ">Install",
        ">>Notes",
        "Windows",
        ">Upgrade",
        ">>Notes",
    )

    assert names == [
        "linux",
        "linux.install",
        "linux.install.notes",
        "macos",
        "macos.install",
        "macos.install.notes",
        "windows",
        "upgrade",
        "upgrade.notes",
    ]


def test_section_at_the_top_keeps_its_bare_title_when_the_others_are_deeper() -> None:
    assert names_of("Notes", "Guide", ">Notes", ">Tips", ">>Notes") == [
        "notes",
        "guide",
        "guide.notes",
        "tips",
        "tips.notes",
    ]


def test_sections_alike_up_to_the_top_are_numbered_from_the_second() -> None:
    names = names_of(
        "Notes",
        "Guide",
        ">Notes",
        "Notes",
        "Guide",
        ">Notes",
        "Manual",
        ">Guide",
        ">>Notes",
        "Notes",
    )

    assert names == [
        "notes",
        "guide",
        "guide.notes",
        "notes~2",
        "guide~2",
        "guide.notes~2",
        "manual",
        "manual.guide",
        "manual.guide.notes",
        "notes~3",
    ]


def test_sections_whose_title_leaves_no_anchor_are_numbered_in_the_whole_document() -> (
    None
):
    names = names_of("???", "Guide", ">!!!", ">>Notes", ">", "...", ">Notes")

    assert names == ["~1", "guide", "~2", "~2.notes", "~3", "~4", "~4.notes"]


def test_document_without_sections_has_only_its_root() -> None:
    text = "no titles here\n"

    units = named_units(Node("root", Span(0, len(text))), text, [], sections_format())

    assert units == (Unit(None, "root", Span(0, len(text)), None),)
