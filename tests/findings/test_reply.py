"""Tests of how the reply of the model is read, whole or cut by the service."""

import json

import pytest

from factai.findings.reply import (
    ReplyProblem,
    ReplyUnreadable,
    complete_elements,
    read_reply,
)

FIRST = {
    "statement": "send() closes {the} adapter",
    "consequence": "",
    "citations": [{"quote": 'adapter.close()  # "always" ]}', "reading": "R1"}],
    "pertinence": "answers",
}
SECOND = {
    "statement": "retries are counted in été \\ twice",
    "consequence": "a request may be sent 4 times",
    "citations": [],
    "pertinence": "incidental",
}
THIRD = {"statement": "third", "consequence": "", "citations": [], "pertinence": "x"}


def reply(*claims: object) -> str:
    return json.dumps({"answer": {"claims": list(claims)}}, ensure_ascii=False)


def test_reply_that_is_one_object_gives_its_claims_in_their_order() -> None:
    assert read_reply(reply(FIRST, SECOND)) == (FIRST, SECOND)


@pytest.mark.parametrize(
    "written",
    [
        "```json\n{}\n```",
        "Here is the answer:\n\n{}\n\nLet me know if you need more.",
        "  \n{}",
    ],
)
def test_text_around_the_object_is_left_out(written: str) -> None:
    text = written.replace("{}", reply(FIRST))

    assert read_reply(text) == (FIRST,)


def test_members_the_contract_does_not_name_have_no_effect() -> None:
    text = json.dumps(
        {"thoughts": ["x"], "answer": {"relations": [], "claims": [FIRST]}}
    )

    assert read_reply(text) == (FIRST,)


NOT_JSON = (
    'the reply is not valid JSON; in a string, write a double quote as \\" and a line'
    " break as \\n"
)
NOT_AN_OBJECT = "the reply is not a JSON object"
# Code cited with its double quotes and line breaks as they are: the string ends early.
CODE_COPIED_AS_IT_IS = (
    '{"answer": {"claims": [{"statement": "s", "citations": [{"quote": "'
    '        if not scheme:\n            raise MissingSchema(f"Invalid URL")'
    '", "reading": "R1"}]}]}}'
)


@pytest.mark.parametrize(
    ("text", "problem", "message"),
    [
        ("", ReplyProblem.NOT_JSON, NOT_JSON),
        ("I cannot answer.", ReplyProblem.NOT_JSON, None),
        ('{"answer": {"claims": [', ReplyProblem.NOT_JSON, None),
        ("}{", ReplyProblem.NOT_JSON, None),
        (CODE_COPIED_AS_IT_IS, ReplyProblem.NOT_JSON, None),
        ('[{"answer": {"claims": []}}]', ReplyProblem.NOT_AN_OBJECT, NOT_AN_OBJECT),
        ('"{\\"answer\\": 1}"', ReplyProblem.NOT_AN_OBJECT, None),
        ('{"claims": []}', ReplyProblem.NO_ANSWER, 'the object has no "answer" object'),
        ('{"answer": [{"claims": []}]}', ReplyProblem.NO_ANSWER, None),
        ('{"answer": null}', ReplyProblem.NO_ANSWER, None),
        ('{"answer": {}}', ReplyProblem.NO_CLAIMS, '"answer" has no "claims" list'),
        ('{"answer": {"claims": {"0": 1}}}', ReplyProblem.NO_CLAIMS, None),
        ('{"answer": {"claims": "none"}}', ReplyProblem.NO_CLAIMS, None),
    ],
)
def test_reply_that_does_not_follow_the_contract_is_refused_with_a_fixed_message(
    text: str, problem: ReplyProblem, message: str | None
) -> None:
    with pytest.raises(ReplyUnreadable) as refused:
        read_reply(text)

    assert refused.value.problem is problem
    assert message is None or refused.value.message == message


@pytest.mark.parametrize(
    ("value", "problem"),
    [
        ("NaN", ReplyProblem.NOT_JSON),
        ("Infinity", ReplyProblem.NOT_JSON),
        ("-Infinity", ReplyProblem.NOT_JSON),
        ("1" * 5000, ReplyProblem.NOT_JSON),
        ("[" * 100_000 + "]" * 100_000, ReplyProblem.NOT_AN_OBJECT),
    ],
)
def test_value_that_is_not_json_or_cannot_be_held_makes_the_reply_unreadable(
    value: str, problem: ReplyProblem
) -> None:
    """A model, or whoever answers in its place, must not stop factai with a value."""
    text = '{"answer": {"claims": [' + value + "]}}"

    with pytest.raises(ReplyUnreadable) as refused:
        read_reply(text)

    assert refused.value.problem is problem
    assert complete_elements(text) == ()


def test_error_carries_nothing_of_the_reply() -> None:
    with pytest.raises(ReplyUnreadable) as refused:
        read_reply('{"answer": {"secret": "hf_abcdefghij"}}')

    assert "hf_abcdefghij" not in f"{refused.value!s} {refused.value!r}"


def test_cut_at_any_point_a_reply_gives_only_claims_the_model_finished() -> None:
    """Every cut of a reply: what is read is a start of its claims, never a part of one."""
    whole = json.dumps(
        {"note": {"a": [1, "}"]}, "answer": {"n": 12, "claims": [FIRST, SECOND, 7]}},
        ensure_ascii=False,
        indent=1,
    )
    elements = (FIRST, SECOND, 7)
    counts = []
    for cut in range(len(whole) + 1):
        found = complete_elements(whole[:cut])
        assert found == elements[: len(found)]
        counts.append(len(found))

    assert counts == sorted(counts)
    assert set(counts) == {0, 1, 2, 3}
    # The first claim is read as soon as its last brace is written, and not before.
    closing_of_first = whole.index('"answers"') + whole[
        whole.index('"answers"') :
    ].index("}")
    assert (counts[closing_of_first], counts[closing_of_first + 1]) == (0, 1)


@pytest.mark.parametrize(
    ("last", "following", "read"),
    [
        ("12", "", 1),
        ("12", ",", 2),
        ("12", "]", 2),
        ("12", " \n ]", 2),
        ("12", " x", 1),
        ("true", "", 1),
        ("null", ",", 2),
        ("tru", "", 1),
        ('"text"', "", 2),
        ("[1, 2]", "", 2),
        ("[1, 2", "", 1),
    ],
)
def test_number_or_word_counts_only_when_what_follows_shows_it_is_whole(
    last: str, following: str, read: int
) -> None:
    """A number cut in two still reads as a number: 12 may be the start of 1250."""
    text = '{"answer": {"claims": [{"statement": "s"}, ' + last + following

    assert len(complete_elements(text)) == read


@pytest.mark.parametrize(
    "text",
    [
        "no object here",
        '{"answer": "claims: [1, 2]"}',
        '{"answer": {"claims": {"0": {"statement": "s"}}}}',
        '{"other": {"answer": {"claims": [1, 2]}}}',
        '{"notes": [1, 2, {"open": ',
        '{"notes": 12',
        '{"answer": {"count": tru',
        '{"answer" {"claims": [1, 2]}}',
        "{'answer': {'claims': [1, 2]}}",
    ],
)
def test_reply_whose_way_to_the_claims_is_not_written_gives_none(text: str) -> None:
    assert complete_elements(text) == ()


def test_reading_stops_at_the_first_claim_that_is_not_whole() -> None:
    text = '{"answer": {"claims": [{"statement": "a"}, {"statement": "b" "x"}, 3, 4]}}'

    assert complete_elements(text) == ({"statement": "a"},)


def test_text_before_the_object_is_left_out_of_a_cut_reply() -> None:
    text = 'Sure:\n```json\n{"answer": {"claims": [{"statement": "a"}, {"stat'

    assert complete_elements(text) == ({"statement": "a"},)


def nested(levels: int) -> str:
    """A reply whose deepest value is that many levels down, the reply itself being the first."""
    return '{"answer": {"claims": [' + "[" * (levels - 3) + "]" * (levels - 3) + "]}}"


def test_reply_with_a_text_that_cannot_be_written_is_not_read() -> None:
    """Half of a surrogate pair, written as an escape, is no text: kept, it would stop factai."""
    half = '{"answer": {"claims": [{"statement": "a"}, {"statement": "b\\ud800c"}, 3]}}'
    pair = '{"answer": {"claims": [{"statement": "b\\ud83d\\ude00c"}]}}'

    with pytest.raises(ReplyUnreadable) as refused:
        read_reply(half)

    assert refused.value.problem is ReplyProblem.NOT_AN_OBJECT
    assert complete_elements(half) == ({"statement": "a"},)
    assert read_reply(pair) == ({"statement": "b\U0001f600c"},)


def test_reply_nested_deeper_than_any_reply_needs_is_not_read() -> None:
    """Written again later, at another depth of the program, it could no longer be."""
    assert read_reply(nested(100)) == complete_elements(nested(100))
    assert len(read_reply(nested(100))) == 1

    with pytest.raises(ReplyUnreadable):
        read_reply(nested(101))
    assert complete_elements(nested(101)) == ()
