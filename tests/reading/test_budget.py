"""Tests of the budget of an observation: how much text may be sent to the model."""

from typing import Any

import pytest

from factai.findings import contract
from factai.lenses import investigate, read_lens
from factai.reading import ContextTooSmall
from factai.reading.budget import budget_for
from factai.reading.estimate import tokens

FILES = {"src/app.py": "def send(request):\n    return request\n"}
START = ["main:src/app.py"]


@pytest.mark.parametrize(
    ("text", "size"),
    [("", 0), ("a", 1), ("abcd", 1), ("abcde", 2), ("é\U0001f600€\n\n", 2)],
)
def test_size_of_a_text_is_its_characters_divided_by_four_rounded_up(
    text: str, size: int
) -> None:
    """Characters, not bytes: the same on every machine, whatever the model."""
    assert tokens(text) == size


def test_budget_is_six_tenths_of_what_instructions_and_reply_leave() -> None:
    budget = budget_for(context=12288, instructions=799, output_reserve=6000)

    assert (budget.reading, budget.quota_permille) == (3293, 600)
    assert 5489 * 600 // 1000 == 3293


def test_context_that_leaves_nothing_to_read_is_refused_with_its_numbers() -> None:
    """One token of budget is a budget; none is a model too small for the instructions."""
    smallest = budget_for(context=1000, instructions=400, output_reserve=598)
    with pytest.raises(ContextTooSmall) as nothing_left:
        budget_for(context=1000, instructions=400, output_reserve=599)
    with pytest.raises(ContextTooSmall):
        budget_for(context=1000, instructions=900, output_reserve=6000)

    assert smallest.reading == 1
    assert (
        nothing_left.value.context,
        nothing_left.value.instructions,
        nothing_left.value.output_reserve,
    ) == (1000, 400, 599)


def test_instructions_are_the_three_fixed_texts_each_estimated_alone(
    indexing: Any,
) -> None:
    """Estimated joined, the same texts could give one token less, and another identity."""
    corpus = indexing(FILES)

    def input_part_of(question: str) -> str:
        return (
            f"=== QUESTION ===\n{question}\n=== STARTING POINTS ===\n{START[0]}\n"
            "=== END INPUT ==="
        )

    # A question and a body whose lengths make the two ways of counting differ.
    question, body = next(
        (question, body)
        for question in ("a", "ab", "abc", "abcd")
        for body in ("a", "ab", "abc", "abcd")
        if tokens(contract.text()) + tokens(body) + tokens(input_part_of(question))
        > tokens(contract.text() + body + input_part_of(question))
    )
    input_part = input_part_of(question)
    lens = read_lens(
        b"---\nformat: 1\nname: probe\nversion: 0.0.1\ndescription: A probe.\n"
        b"input: question\n---\n" + body.encode()
    )
    alone = tokens(contract.text()) + tokens(body) + tokens(input_part)

    planned = corpus.plan(question, START, lens=lens)

    assert planned.input_part == input_part
    assert planned.identity.budget.instructions == alone


def test_reply_is_given_the_limit_of_the_settings_or_six_thousand_tokens(
    indexing: Any,
) -> None:
    corpus = indexing(FILES)

    by_default, default_provider = corpus.observe("What?", START, [indexing.answer()])
    chosen, chosen_provider = corpus.observe(
        "What?", START, [indexing.answer()], settings=indexing.model(32768, 1500)
    )

    assert [
        (
            observed.identity.budget.output_reserve,
            provider.requests[0].max_output_tokens,
        )
        for observed, provider in (
            (by_default, default_provider),
            (chosen, chosen_provider),
        )
    ] == [(6000, 6000), (1500, 1500)]
    assert by_default.identity.budget.reading == (
        (32768 - by_default.identity.budget.instructions - 6000) * 600 // 1000
    )


def test_model_whose_context_does_not_hold_the_instructions_is_refused(
    indexing: Any,
) -> None:
    corpus = indexing(FILES)
    instructions = corpus.plan("What?", START).identity.budget.instructions

    with pytest.raises(ContextTooSmall) as refused:
        corpus.plan("What?", START, settings=indexing.model(instructions + 6001))

    assert refused.value.instructions == instructions
    assert investigate().body in corpus.plan("What?", START).lens_body
