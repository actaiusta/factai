"""Tests of the elements of a reply: which are claims, and what a badly written one becomes."""

import pytest

from factai.findings.elements import Asked, Draft, Refused, drafted
from factai.findings.model import Detail, Need, NeedKind, Pertinence, UnreadableElement

SOURCE = NeedKind.SOURCE
PRECISE = NeedKind.PRECISE_QUOTE


def test_elements_take_the_number_of_their_place_and_those_that_state_nothing_keep_it() -> (
    None
):
    """A claim keeps its number whatever is written before it."""
    elements = [
        {"statement": "first"},
        "just a text",
        {"statment": "misspelled"},
        {"statement": 7},
        ["a", "list"],
        None,
        {"statement": "seventh", "consequence": "so what", "pertinence": "incidental"},
    ]

    found = drafted(elements)

    assert found == (
        Draft(1, "first", "", (), None),
        UnreadableElement(2, '"just a text"'),
        UnreadableElement(3, '{"statment":"misspelled"}'),
        UnreadableElement(4, '{"statement":7}'),
        UnreadableElement(5, '["a","list"]'),
        UnreadableElement(6, "null"),
        Draft(7, "seventh", "so what", (), Pertinence.INCIDENTAL),
    )


@pytest.mark.parametrize(
    ("written", "consequence", "pertinence"),
    [
        ({}, "", None),
        ({"consequence": None, "pertinence": None}, "", None),
        ({"consequence": ["x"], "pertinence": "ANSWERS"}, "", None),
        ({"consequence": 3, "pertinence": ["answers"]}, "", None),
        ({"consequence": "", "pertinence": "answers"}, "", Pertinence.ANSWERS),
        ({"consequence": " x ", "pertinence": "relevant"}, " x ", None),
    ],
)
def test_field_of_a_claim_that_is_badly_written_counts_as_not_written(
    written: dict[str, object], consequence: str, pertinence: Pertinence | None
) -> None:
    (claim,) = drafted([{"statement": "s", **written}])

    assert isinstance(claim, Draft)
    assert (claim.consequence, claim.pertinence) == (consequence, pertinence)


@pytest.mark.parametrize("citations", [None, "R1", {"quote": "q"}, 3, []])
def test_citations_that_are_not_a_list_are_no_citations(citations: object) -> None:
    (claim,) = drafted([{"statement": "s", "citations": citations}])

    assert isinstance(claim, Draft) and claim.citations == ()


@pytest.mark.parametrize(
    ("written", "need"),
    [
        ("R1", Need(SOURCE, Detail.MALFORMED_CITATION)),
        (["quote", "q"], Need(SOURCE, Detail.MALFORMED_CITATION)),
        (None, Need(SOURCE, Detail.MALFORMED_CITATION)),
        ({}, Need(SOURCE, Detail.MALFORMED_CITATION)),
        ({"quote": 5, "reading": "R1"}, Need(SOURCE, Detail.MALFORMED_CITATION)),
        ({"reading": "R1"}, Need(SOURCE, Detail.MALFORMED_CITATION)),
        ({"evidence": "E-1"}, Need(SOURCE, Detail.UNKNOWN_IDENTIFIER)),
        ({"unit": "Session.send"}, Need(PRECISE, Detail.UNIT_WITHOUT_QUOTE)),
        (
            {"unit": "Session.send", "quote": None},
            Need(PRECISE, Detail.UNIT_WITHOUT_QUOTE),
        ),
        # The first that applies: evidence is not shown, whatever else is named.
        (
            {"evidence": "E-1", "unit": "Session.send"},
            Need(SOURCE, Detail.UNKNOWN_IDENTIFIER),
        ),
    ],
)
def test_citation_with_no_text_to_look_for_has_the_need_that_says_why(
    written: object, need: Need
) -> None:
    (claim,) = drafted([{"statement": "s", "citations": [written]}])

    assert isinstance(claim, Draft)
    (citation,) = claim.citations
    assert isinstance(citation, Refused) and citation.need == need


@pytest.mark.parametrize(
    ("named", "reading", "unit", "hinted"),
    [
        ({}, None, None, False),
        ({"reading": "R3"}, 3, None, True),
        ({"reading": "R12"}, 12, None, True),
        ({"unit": "Session.send"}, None, "Session.send", True),
        # A reading that is not written as one names no place.
        ({"reading": "R0"}, None, None, True),
        ({"reading": "R03"}, None, None, True),
        ({"reading": "r3"}, None, None, True),
        ({"reading": " R3"}, None, None, True),
        ({"reading": 3}, None, None, True),
        ({"reading": "R" + "9" * 5000}, None, None, True),
        ({"unit": ["Session.send"]}, None, None, True),
        # Both named: the reading is where the text was copied from.
        ({"reading": "R2", "unit": "Session.send"}, 2, None, True),
        # Evidence beside a text to look for changes nothing.
        ({"evidence": "E-1"}, None, None, False),
    ],
)
def test_citation_says_where_its_text_is_with_a_reading_or_with_a_unit(
    named: dict[str, object], reading: int | None, unit: str | None, hinted: bool
) -> None:
    (claim,) = drafted([{"statement": "s", "citations": [{"quote": "q", **named}]}])

    assert isinstance(claim, Draft)
    (citation,) = claim.citations
    assert isinstance(citation, Asked)
    assert (citation.quote, citation.reading, citation.unit, citation.hinted) == (
        "q",
        reading,
        unit,
        hinted,
    )


def test_citation_is_kept_as_it_was_written_whatever_it_holds() -> None:
    """Numbers no canonical form takes, and members the contract does not name."""
    written = {"quote": "q", "confidence": 0.75, "line": 2**70, "tags": ["a", None]}

    (claim,) = drafted([{"statement": "s", "citations": [written, 1.5]}])

    assert isinstance(claim, Draft)
    assert [citation.written for citation in claim.citations] == [
        '{"quote":"q","confidence":0.75,"line":1180591620717411303424,"tags":["a",null]}',
        "1.5",
    ]
