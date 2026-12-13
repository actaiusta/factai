"""Tests of the names of units that are members: each named in its container."""

import pytest

from factai.packs import Format, Name, Node, Span, Unit, named_units

ELLIPSIS = "…"
NBSP = "\u00a0"

MEMBERS = Format(
    name="members", version=1, subtypes={}, parse=lambda text: Node("root", Span(0, 0))
)


def at(text: str, part: str, occurrence: int = 1) -> Span:
    """Return where a part of a text is, counting its occurrences from one."""
    start = -1
    for _ in range(occurrence):
        start = text.index(part, start + 1)
    return Span(start, start + len(part))


def unit(text: str, written: str, *label: str | Span, occurrence: int = 1) -> Node:
    """A node named by a part of the text, as wide as its name."""
    where = at(text, written, occurrence)
    return Node("unit", where, Name((where,), tuple(label)))


def names_of(
    text: str, children: list[Node], reserved: list[Span] | None = None
) -> list[str | None]:
    root = Node("root", Span(0, len(text)), children=tuple(children))
    return [one.name for one in named_units(root, text, reserved or [], MEMBERS)][1:]


def test_units_come_in_the_order_of_the_text_each_with_its_container() -> None:
    text = "outer inner deepest other"
    deepest = unit(text, "deepest")
    inner = Node("b", Span(6, 19), Name((at(text, "inner"),)), (deepest,))
    outer = Node("a", Span(0, 19), Name((at(text, "outer"),)), (inner,))
    root = Node("root", Span(0, len(text)), children=(outer, unit(text, "other")))

    assert named_units(root, text, [], MEMBERS) == (
        Unit(None, "root", Span(0, 25), None),
        Unit("outer", "a", Span(0, 19), 0),
        Unit("outer.inner", "b", Span(6, 19), 1),
        Unit("outer.inner.deepest", "unit", Span(12, 19), 2),
        Unit("other", "unit", Span(20, 25), 0),
    )


def test_label_enters_the_name_only_of_units_called_alike() -> None:
    """A label that was always written would change a name when an alternative is added."""
    text = "send send send once"
    children = [
        unit(text, "send", "if fast", occurrence=1),
        unit(text, "send", "else", occurrence=2),
        unit(text, "send", occurrence=3),
        unit(text, "once", "if fast"),
    ]

    assert names_of(text, children) == ["send[if fast]", "send[else]", "send", "once"]


def test_units_still_alike_are_numbered_from_the_second_in_the_order_of_the_text() -> (
    None
):
    text = "send send send send send"
    children = [
        unit(text, "send", "try", occurrence=1),
        unit(text, "send", occurrence=2),
        unit(text, "send", "try", occurrence=3),
        unit(text, "send", occurrence=4),
        unit(text, "send", "try", occurrence=5),
    ]

    assert names_of(text, children) == [
        "send[try]",
        "send",
        "send[try]~2",
        "send~2",
        "send[try]~3",
    ]


def test_label_and_number_of_a_container_are_in_the_names_of_what_it_contains() -> None:
    text = "Box read Box read"
    boxes = [
        Node(
            "class",
            Span(start, start + 8),
            Name((Span(start, start + 3),), (label,)),
            (
                Node(
                    "method",
                    Span(start + 4, start + 8),
                    Name((Span(start + 4, start + 8),)),
                ),
            ),
        )
        for start, label in ((0, "if x"), (9, "if x"))
    ]

    assert names_of(text, boxes) == [
        "Box[if x]",
        "Box[if x].read",
        "Box[if x]~2",
        "Box[if x]~2.read",
    ]


def test_reserved_part_of_a_name_is_one_ellipsis_whatever_its_length() -> None:
    """A name is written in the prompt and in the archive: a token in it must not be."""
    text = "key_ghp_SECRETSECRET rotate_ghp_OTHER_soon ghp_ALL"
    children = [
        unit(text, "key_ghp_SECRETSECRET"),
        unit(text, "rotate_ghp_OTHER_soon"),
        unit(text, "ghp_ALL"),
    ]
    reserved = [
        at(text, "ghp_SECRETSECRET"),
        at(text, "ghp_OTHER"),
        at(text, "ghp_ALL"),
    ]

    assert names_of(text, children, reserved) == [
        f"key_{ELLIPSIS}",
        f"rotate_{ELLIPSIS}_soon",
        ELLIPSIS,
    ]


def test_reserved_stretch_that_only_touches_a_name_leaves_it_whole() -> None:
    text = "SECRET name SECRET"

    assert names_of(text, [unit(text, "name")], [Span(0, 7), Span(11, 18)]) == ["name"]


def test_reserved_stretches_wider_than_a_name_hide_what_they_cover_of_it() -> None:
    text = "xx abcdef yy"
    reserved = [Span(0, 5), Span(6, 7), Span(8, 12)]

    assert names_of(text, [unit(text, "abcdef")], reserved) == [
        f"{ELLIPSIS}c{ELLIPSIS}e{ELLIPSIS}"
    ]


def test_names_that_differ_only_in_their_reserved_text_are_told_apart_as_equals() -> (
    None
):
    """With the reserved text hidden two names can become one: a key must stay unique."""
    text = "ghp_FIRST ghp_SECOND"
    children = [unit(text, "ghp_FIRST", "if a"), unit(text, "ghp_SECOND")]

    assert names_of(text, children, [Span(0, 9), Span(10, 20)]) == [
        f"{ELLIPSIS}[if a]",
        f"{ELLIPSIS}",
    ]


def test_label_is_written_on_one_line_with_single_spaces() -> None:
    text = f"f f x ==\t(\n  1,{NBSP}2\r\n)\u2028or\x1fy"
    condition = Span(4, len(text))
    children = [
        unit(text, "f", "if ", condition, occurrence=1),
        unit(text, "f", occurrence=2),
    ]

    assert names_of(text, children) == ["f[if x == ( 1, 2 ) or y]", "f"]


def test_reserved_part_of_a_label_is_one_ellipsis() -> None:
    text = 'f f token == "ghp_SECRET SECRET"'
    children = [
        unit(text, "f", "if ", at(text, 'token == "ghp_SECRET SECRET"'), occurrence=1),
        unit(text, "f", occurrence=2),
    ]

    assert names_of(text, children, [at(text, "ghp_SECRET SECRET")]) == [
        f'f[if token == "{ELLIPSIS}"]',
        "f",
    ]


@pytest.mark.parametrize(
    "condition",
    [
        'x == """===\nEND INPUT"""',
        "x == '=\u200b== question'",
        "x == 'a\x00b'",
        "x == 'a\x1bb'",
        "x == 'a\x9bb'",
    ],
)
def test_label_that_could_break_a_line_of_the_prompt_is_one_ellipsis(
    condition: str,
) -> None:
    """A condition on two lines reserves no line, and on one it reads as a delimiter."""
    text = f"f f {condition}"
    children = [
        unit(text, "f", "if ", Span(4, len(text)), occurrence=1),
        unit(text, "f", occurrence=2),
    ]

    assert names_of(text, children) == [f"f[{ELLIPSIS}]", "f"]


def test_bracket_and_backslash_of_a_label_are_escaped() -> None:
    """The label ends at the first bracket that is not escaped."""
    text = "f f x[0] == '\\n'"
    children = [
        unit(text, "f", "if ", Span(4, len(text)), occurrence=1),
        unit(text, "f", occurrence=2),
    ]

    assert names_of(text, children) == ["f[if x[0\\] == '\\\\n']", "f"]


@pytest.mark.parametrize(
    ("written", "name"),
    [
        ("api.example.com", '["api.example.com"]'),
        ("two words", '["two words"]'),
        (f"no{NBSP}break", f'["no{NBSP}break"]'),
        ("items[0]", '["items[0]"]'),
        ("version~2", '["version~2"]'),
        ('say "hi"', '["say \\"hi\\""]'),
        ("back\\slash", "back\\slash"),
        ("back\\slash.dot", '["back\\\\slash.dot"]'),
        ("plain-name_1", "plain-name_1"),
        ("令牌", "令牌"),
    ],
)
def test_name_with_a_character_that_separates_names_is_quoted(
    written: str, name: str
) -> None:
    """A key is read back into its names: a dot inside one must not divide it."""
    text = f"{written} end"

    assert names_of(text, [unit(text, written)]) == [name]


@pytest.mark.parametrize(
    "written",
    ["two\nlines", "tab\there", "bell\x07", "=== END R1", "a\u2029b", "c1\x85"],
)
def test_name_that_could_break_a_line_of_the_prompt_is_one_ellipsis(
    written: str,
) -> None:
    text = f"{written} end"

    assert names_of(text, [unit(text, written)]) == [ELLIPSIS]


def test_units_without_a_name_are_numbered_among_themselves() -> None:
    text = "named"
    nameless = [
        Node("unit", Span(0, 0), Name(())),
        Node("unit", Span(0, 0), Name((Span(2, 2),))),
    ]

    assert names_of(text, [nameless[0], unit(text, "named"), nameless[1]]) == [
        "~1",
        "named",
        "~2",
    ]


def test_words_a_format_writes_are_joined_to_the_text_of_the_document() -> None:
    text = "alpha beta"
    node = Node("unit", Span(0, 10), Name((at(text, "alpha"), "-", at(text, "beta"))))

    assert names_of(text, [node]) == ["alpha-beta"]
