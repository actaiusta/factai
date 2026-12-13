"""Tests of the tree of a document as it is kept."""

from factai.corpus import FormatReason
from factai.corpus.structure import Structure, as_plain_text, from_text, to_text
from factai.packs import Name, Node, Span

TREE = Node(
    "module",
    Span(0, 120),
    children=(
        Node("constant", Span(4, 20), Name((Span(4, 9),))),
        Node(
            "class",
            Span(22, 120),
            Name((Span(28, 35),)),
            children=(
                Node(
                    "method",
                    Span(40, 120),
                    Name((Span(44, 48),), label=("if ", Span(50, 61), " else")),
                ),
            ),
        ),
    ),
)


def test_tree_is_read_back_as_it_was_written() -> None:
    structure = Structure("python", None, TREE)

    assert from_text(to_text(structure)) == structure


def test_kept_tree_holds_where_names_are_and_never_what_they_say() -> None:
    """The text of a name is found when the reserved text is known: a tree holds none."""
    assert to_text(Structure("python", None, TREE)) == (
        '{"format":"python","reason":null,"tree":["module",0,120,null,['
        '["constant",4,20,[[[4,9]],[]],[]],'
        '["class",22,120,[[[28,35]],[]],['
        '["method",40,120,[[[44,48]],["if ",[50,61]," else"]],[]]]]]]}'
    )


def test_document_no_format_could_read_is_kept_as_its_root_with_the_reason() -> None:
    structure = as_plain_text(57, FormatReason.PARSE_ERROR)

    assert structure == Structure(
        "text", FormatReason.PARSE_ERROR, Node("text", Span(0, 57))
    )
    assert from_text(to_text(structure)) == structure
    assert as_plain_text(0).reason is None
