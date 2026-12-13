"""What a replay changed, field by field, and the counts that say its effect on the anchoring."""

from factai_dev.replay.counts import tally, transitions
from factai_dev.replay.differences import ABSENT, Change, changes


def claim(
    state: str, needs: list[dict[str, object]], finding: str | None
) -> dict[str, object]:
    return {
        "number": 1,
        "statement": "send() passes the request on.",
        "citations": [
            {"written": '{"quote":"x"}', "hint": "absent", "anchor": None, "need": None}
        ],
        "state": state,
        "needs": needs,
        "finding": finding,
    }


SHOW = {"kind": "show", "unit": "main:a.py::f", "fingerprint": "ab", "size": 9}
NOT_FOUND = {"kind": "source", "detail": "text_not_found"}
POSITIONS = {"kind": "precise_quote", "detail": "positions", "count": 3}


def test_only_the_fields_that_differ_are_changes_each_at_its_path() -> None:
    recorded = {1: claim("anchored", [], "F-91e2"), 2: {"unreadable": "9f"}}
    replayed = {1: claim("pending", [POSITIONS], None), 2: {"unreadable": "9f"}}

    found = changes(recorded, replayed)

    assert found == (
        Change(1, "/state", "anchored", "pending"),
        Change(1, "/needs/0", ABSENT, POSITIONS),
        Change(1, "/finding", "F-91e2", None),
    )


def test_element_on_one_side_only_is_one_change_of_the_whole_element() -> None:
    recorded = {3: claim("pending", [NOT_FOUND], None)}
    replayed = {0: {"unreadable_reply": "9f"}, 3: claim("pending", [NOT_FOUND], None)}

    assert changes(recorded, replayed) == (
        Change(0, "", ABSENT, {"unreadable_reply": "9f"}),
    )


def test_values_equal_as_written_are_not_a_change() -> None:
    # Compared as the replay compares, in the canonical serialization: 1.0 and 1 are
    # written alike there, true and 1 are not.
    assert changes({1: {"count": 1}}, {1: {"count": 1}}) == ()
    assert changes({1: {"count": 1.0}}, {1: {"count": 1}}) == ()
    assert changes({1: {"flag": True}}, {1: {"flag": 1}}) == (
        Change(1, "/flag", True, 1),
    )


def test_tally_counts_claims_by_state_needs_by_kind_and_detail_and_the_findings() -> (
    None
):
    elements = {
        0: {"unreadable_reply": "9f"},
        1: claim("anchored", [], "F-91e2"),
        2: {"unreadable": "9f"},
        3: claim("pending", [SHOW, NOT_FOUND], None),
        4: claim("pending", [POSITIONS, NOT_FOUND], None),
    }

    counted = tally(elements)

    assert counted.states == {
        "anchored": 1,
        "pending": 2,
        "unreadable": 1,
        "unreadable_reply": 1,
    }
    assert counted.needs == {
        "show": 1,
        "source text_not_found": 2,
        "precise_quote positions": 1,
    }
    assert counted.findings == frozenset({"F-91e2"})


def test_transitions_follow_each_place_from_its_recorded_state_to_its_replayed_one() -> (
    None
):
    recorded = {
        1: claim("anchored", [], "F-1"),
        2: claim("anchored", [], "F-2"),
        3: claim("pending", [NOT_FOUND], None),
    }
    replayed = {
        1: claim("pending", [POSITIONS], None),
        2: claim("anchored", [], "F-2"),
        3: {"unreadable": "9f"},
        4: claim("pending", [NOT_FOUND], None),
    }

    assert transitions(recorded, replayed) == {
        ("anchored", "pending"): 1,
        ("pending", "unreadable"): 1,
        ("none", "pending"): 1,
    }
