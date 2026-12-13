"""`factai ask` when the starting points do not fit in the budget of reading."""

import json
from typing import Any

import pytest

# The smallest context the instructions and the reply leave room in: a budget of
# reading of some hundreds of tokens, which none of the logs fits in.
SMALL = {"FACTAI_MODEL_CONTEXT_TOKENS": "8192"}
FILES = {
    "logs/orders.log": "order late\n" * 900,
    "logs/returns.log": "return late\n" * 700,
    "logs/stock.log": "stock low\n" * 500,
    "docs/small.md": "# Small\n\nIt fits.\n",
}
QUESTION = "How many orders were late?"


def ask(factai: Any, *arguments: str, **options: Any) -> Any:
    environment = {**factai.model_environment, **SMALL}
    return factai("ask", *arguments, environment=environment, **options)


def starting(*keys: str) -> list[str]:
    return [part for key in keys for part in ("--from", key)]


def sizes(factai: Any, *keys: str) -> list[int]:
    """The sizes of the starting points, as the plan gives them."""
    ran = ask(factai, QUESTION, *starting(*keys), "--plan", "--format", "json")
    return [step["size"] for step in json.loads(ran.out)["data"]["plan"]["steps"]]


@pytest.mark.parametrize(
    "keys",
    [("orders.log",), ("orders.log", "returns.log", "stock.log")],
)
def test_each_starting_point_not_read_has_its_size_under_the_coverage(
    indexing: Any, factai: Any, keys: tuple[str, ...]
) -> None:
    indexing(FILES)
    written = [f"logs/{key}" for key in keys]
    width = max(len(key) for key in written)
    expected = [
        f"           {key.ljust(width)}  not read (budget): {size:,} tokens"
        for key, size in zip(written, sizes(factai, *keys), strict=True)
    ]

    ran = ask(factai, QUESTION, *starting(*keys))

    lines = ran.out.splitlines()
    assert ran.code == 2
    assert lines[-len(keys) - 2].startswith("Coverage   0 of ")
    assert lines[-len(keys) - 1 : -1] == expected
    assert lines[-1] == "Status     interrupted (budget)"


def test_a_reused_observation_says_the_same(indexing: Any, factai: Any) -> None:
    indexing(FILES)
    first = ask(factai, QUESTION, *starting("orders.log"))

    again = ask(factai, QUESTION, *starting("orders.log"))

    assert again.code == 2
    assert again.out.splitlines()[1:] == first.out.splitlines()[1:]
    assert "reused" in again.out.splitlines()[0]


def test_a_starting_point_left_out_is_named_also_when_another_was_read(
    indexing: Any, factai: Any
) -> None:
    indexing(FILES)
    (size,) = sizes(factai, "orders.log")

    ran = ask(
        factai,
        QUESTION,
        *starting("small.md", "orders.log"),
        replies=[factai.answer()],
    )

    lines = ran.out.splitlines()
    coverage = next(i for i, line in enumerate(lines) if line.startswith("Coverage"))
    assert "1 not read (budget)" in lines[coverage]
    assert lines[coverage + 1] == (
        f"           logs/orders.log  not read (budget): {size:,} tokens"
    )


def test_why_names_them_in_its_steps_and_not_again_under_the_coverage(
    indexing: Any, factai: Any
) -> None:
    indexing(FILES)
    ran = ask(factai, QUESTION, *starting("orders.log"))
    name = ran.out.split(" · ")[1]

    lines = factai("why", name).out.splitlines()

    assert sum("not read (budget):" in line for line in lines) == 1
    assert lines[-2].startswith("Coverage   0 of 1 starting point read")
    assert lines[-1] == "Status     interrupted (budget)"
