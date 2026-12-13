"""Tests of the rules a tree must keep, whatever format returns it."""

import pytest

from factai.packs import Format, InvalidTree, Kind, Name, Node, Span, TreeFault, verify

TEXT_LENGTH = 100


def a_format() -> Format:
    return Format(
        name="sample",
        version=1,
        subtypes={"root": Kind.SECTION, "part": Kind.SECTION},
        parse=lambda text: Node("root", Span(0, len(text))),
    )


def part(start: int, end: int, *children: Node, subtype: str = "part") -> Node:
    return Node(subtype, Span(start, end), Name((Span(start, end),)), children)


def root(*children: Node, end: int = TEXT_LENGTH) -> Node:
    return Node("root", Span(0, end), children=children)


def test_tree_whose_units_nest_and_follow_each_other_is_accepted() -> None:
    tree = root(
        part(0, 40, part(0, 10), part(10, 10), part(10, 40, part(20, 30))),
        part(40, 100),
    )

    verify(tree, TEXT_LENGTH, a_format())


@pytest.mark.parametrize(
    ("tree", "fault"),
    [
        (root(end=99), TreeFault.ROOT_IS_NOT_THE_WHOLE_TEXT),
        (Node("root", Span(1, 100)), TreeFault.ROOT_IS_NOT_THE_WHOLE_TEXT),
        (
            Node("root", Span(0, 100), Name((Span(0, 4),))),
            TreeFault.ROOT_IS_NOT_THE_WHOLE_TEXT,
        ),
        (Node("page", Span(0, 100)), TreeFault.UNKNOWN_SUBTYPE),
        (root(part(0, 10, subtype="chapter")), TreeFault.UNKNOWN_SUBTYPE),
        (root(Node("part", Span(0, 10))), TreeFault.UNIT_WITHOUT_A_NAME),
        (root(part(0, 50, part(40, 60))), TreeFault.OUTSIDE_ITS_CONTAINER),
        (root(part(10, 50, part(5, 20))), TreeFault.OUTSIDE_ITS_CONTAINER),
        (root(part(90, 101)), TreeFault.OUTSIDE_ITS_CONTAINER),
        (root(part(30, 20)), TreeFault.OUTSIDE_ITS_CONTAINER),
        (root(part(0, 50), part(49, 60)), TreeFault.UNITS_OVERLAP),
        (root(part(50, 60), part(0, 10)), TreeFault.UNITS_OVERLAP),
        (root(part(0, 50, part(10, 30), part(20, 40))), TreeFault.UNITS_OVERLAP),
        (
            root(Node("part", Span(0, 10), Name((Span(95, 101),)))),
            TreeFault.NAME_OUTSIDE_THE_TEXT,
        ),
        (
            root(Node("part", Span(0, 10), Name((Span(0, 4),), ("if ", Span(-1, 3))))),
            TreeFault.NAME_OUTSIDE_THE_TEXT,
        ),
    ],
)
def test_tree_that_breaks_a_rule_is_refused_with_the_rule_it_breaks(
    tree: Node, fault: TreeFault
) -> None:
    """A unit outside its container would show text that is not of its container."""
    with pytest.raises(InvalidTree) as caught:
        verify(tree, TEXT_LENGTH, a_format())

    assert caught.value.fault is fault


def test_label_of_a_unit_may_be_written_outside_it() -> None:
    """The condition of an alternative definition is written before the definition."""
    labelled = Node("part", Span(50, 60), Name((Span(50, 54),), ("if ", Span(10, 20))))

    verify(root(labelled), TEXT_LENGTH, a_format())
