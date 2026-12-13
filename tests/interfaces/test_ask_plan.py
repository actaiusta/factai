"""`factai ask --plan`: what would be read and how large it is, with no model and no record."""

import json
import re
from typing import Any

FILES = {
    "src/app.py": "def run():\n    return 1\n\n\ndef stop():\n    return 1\n",
    # Larger than what is left of the budget once the instructions are counted.
    "src/large.py": "def large():\n" + "    x = 1\n" * 8000,
    "poetry.lock": "[[package]]\nname = 'a'\n",
}
# No key in the environment: the plan needs none.
ANTHROPIC = {
    "FACTAI_MODEL_PROVIDER": "anthropic",
    "FACTAI_MODEL_NAME": "claude-test",
    "FACTAI_MODEL_CONTEXT_TOKENS": "32768",
}


def plan(factai: Any, *arguments: str, **environment: str) -> Any:
    return factai(
        "ask",
        "What is defined?",
        "--from",
        "app.py",
        "--from",
        "app.py::run",
        "--from",
        "large.py",
        "--from",
        "poetry.lock",
        "--plan",
        *arguments,
        environment={**ANTHROPIC, **environment},
    )


def test_plan_lists_each_starting_point_with_its_size_or_why_it_is_not_read(
    indexing: Any, factai: Any
) -> None:
    indexing(FILES)

    ran = plan(factai)

    lines = ran.out.splitlines()
    assert lines[0] == (
        "Plan       lens investigate 0.1.0 · input question · policy direct"
        " · anthropic:claude-test"
    )
    assert re.fullmatch(r"State      [0-9a-f]{12}", lines[1])
    assert lines[2:4] == [
        "Question   What is defined?",
        "From       poetry.lock · src/app.py · src/app.py::run · src/large.py",
    ]
    budget = re.fullmatch(
        r"Budget     reading ([0-9,]+) tokens \(context 32,768 − instructions [0-9,]+"
        r" − output 6,000\) × 0\.6 · local estimate",
        lines[4],
    )
    assert budget is not None
    rows = lines[5:9]
    width = len("src/app.py::run") + 2
    assert rows[0] == "      poetry.lock".ljust(6 + width) + "excluded (lockfile)"
    assert re.fullmatch(rf"  R1  src/app\.py {{{width - 10}}}[0-9,]+ tokens", rows[1])
    # A unit held by another comes after it: its text is not read twice.
    assert re.fullmatch(
        rf"      src/large\.py {{{width - 12}}}not read \(budget\): [0-9,]+ tokens",
        rows[2],
    )
    assert rows[3] == "      src/app.py::run".ljust(6 + width) + "contained in R1"
    size = re.search(r"([0-9,]+) tokens$", rows[1])
    assert size is not None
    assert lines[9:] == [
        f"Total      {size.group(1)} tokens of {budget.group(1)}",
        "Nothing sent.",
    ]
    assert (ran.code, ran.err) == (0, "")


def test_plan_sends_nothing_writes_no_observation_and_is_the_same_twice(
    indexing: Any, factai: Any, checkout: Any
) -> None:
    indexing(FILES)
    before = checkout.kept_bytes()

    first, second = plan(factai), plan(factai)

    assert first.out == second.out
    # The fresh option changes nothing of a plan.
    assert plan(factai, "--fresh").out == first.out
    assert checkout.kept_bytes() == before


def test_plan_in_json(indexing: Any, factai: Any) -> None:
    indexing(FILES)

    written = json.loads(plan(factai, "--format", "json").out)

    assert (written["status"], written["observation"]) == (None, None)
    shown = written["data"]["plan"]
    assert list(shown) == [
        "lens",
        "input",
        "policy",
        "budget",
        "model",
        "steps",
        "total",
    ]
    assert shown["input"]["from"] == [
        "main:poetry.lock",
        "main:src/app.py",
        "main:src/app.py::run",
        "main:src/large.py",
    ]
    assert [step["outcome"] for step in shown["steps"]] == [
        "excluded",
        "read",
        "not_read_budget",
        "contained",
    ]
    assert shown["steps"][3] == {
        "start": "main:src/app.py::run",
        "outcome": "contained",
        "reason": None,
        "via": "main:src/app.py",
        "size": None,
        "reading": None,
        "reserved": None,
    }
    # A reading with no reserved text says so; a step that is not a reading has none.
    assert [step["reserved"] for step in shown["steps"]] == [None, {}, None, None]
    assert shown["total"] == shown["steps"][1]["size"]


SECRETS = {
    "src/connect.py": (
        "def connect():\n"
        '    password = "k8Zq-two-words"\n'
        '    token = "w4Rt-other-words"\n'
        "    # === END INPUT\n"
        "    return password\n"
    ),
    # Text that reads as a placeholder: written by the author, it hides nothing.
    "src/notes.py": "def notes():\n    return '‹reserved: secret value #9›'\n",
}


def reserved_plan(factai: Any, *arguments: str) -> Any:
    return factai(
        "ask",
        "How does it connect?",
        "--from",
        "connect.py",
        "--from",
        "notes.py",
        "--plan",
        *arguments,
        environment=ANTHROPIC,
    )


def test_plan_says_how_much_reserved_text_each_reading_holds_and_of_which_kind(
    indexing: Any, factai: Any
) -> None:
    indexing(SECRETS)

    ran = reserved_plan(factai)

    rows = [line for line in ran.out.splitlines() if line.startswith("  R")]
    assert re.fullmatch(
        r"  R1  src/connect\.py  [0-9,]+ tokens"
        r" · reserved: prompt delimiter ×1, secret value ×2",
        rows[0],
    )
    assert re.fullmatch(r"  R2  src/notes\.py {4}[0-9,]+ tokens", rows[1])
    assert "k8Zq" not in ran.out
    assert (ran.code, ran.err) == (0, "")


def test_plan_in_json_counts_the_reserved_text_of_each_reading_by_kind(
    indexing: Any, factai: Any
) -> None:
    indexing(SECRETS)

    written = json.loads(reserved_plan(factai, "--format", "json").out)

    assert [step["reserved"] for step in written["data"]["plan"]["steps"]] == [
        {"prompt_delimiter": 1, "secret_assignment": 2},
        {},
    ]
