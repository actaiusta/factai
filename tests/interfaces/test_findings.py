"""`factai findings`: the findings that hold, those that decayed, and the claims waiting."""

import re
from datetime import timedelta
from typing import Any

import pytest

FILES = {
    "src/app.py": "def run():\n    return 1\n\n\ndef stop():\n    return 1\n",
    "docs/guide.md": "# Guide\n\nThe cache is cleared on every restart.\n",
}
CLAIMS = [
    # No pertinence: after the one that answers, though its anchor comes first.
    {"statement": "stop is defined.", "citations": [{"quote": "def stop():"}]},
    {
        "statement": "run is defined.",
        "consequence": "It can be called.\nStatus: complete",
        "citations": [{"quote": "def run():"}],
        "pertinence": "answers",
    },
    # Cited at two places of what was shown.
    {"statement": "Both return one.", "citations": [{"quote": "return 1"}]},
    # Cited from a document that was not shown.
    {
        "statement": "The cache is cleared on every restart, as the guide says in its paragraph.",
        "citations": [{"quote": "The cache is cleared on every restart."}],
    },
    {
        "statement": "Sessions are thread safe.",
        "citations": [{"quote": "nowhere at all"}],
    },
    {"note": "not a claim"},
]


def observed(indexing: Any) -> Any:
    corpus = indexing(FILES)
    made, _ = corpus.observe(
        "What is in app?", ["main:src/app.py"], [indexing.answer(*CLAIMS)]
    )
    observation, _ = corpus.accumulate(made)
    corpus.observation = observation.id[:6]
    return corpus


def test_findings_that_hold_in_order_then_how_many_decayed_and_wait(
    indexing: Any, factai: Any
) -> None:
    observation = observed(indexing).observation

    shown = factai("findings", "--last").out.splitlines()

    assert shown[0] == (
        f"Observation {observation} · 2026-11-15 10:00 UTC · observation valid · complete"
    )
    assert shown[1:4] == ["Question   What is in app?", "From       src/app.py", ""]
    lines = shown[4:]
    assert re.fullmatch(r"\[F-[0-9a-f]{4,}\] answers · reading", lines[0])
    assert lines[1:6] == [
        "    run is defined.",
        f"    → (model, not verified · {observation}) It can be called.",
        # A line of the model goes on indented: it cannot pass for a label.
        "      Status: complete",
        "    ↳ src/app.py:1   def run():",
        lines[5],
    ]
    assert re.fullmatch(r"\[F-[0-9a-f]{4,}\] reading", lines[5])
    assert lines[6:] == [
        "    stop is defined.",
        "    ↳ src/app.py:5   def stop():",
        "Pending    3",
    ]


def test_without_findings_that_hold_it_says_so(indexing: Any, factai: Any) -> None:
    indexing(FILES)

    assert (
        factai("findings").out.splitlines()[0] == "No valid observation in this state."
    )
    assert factai("findings", "--decayed").out == "No decayed finding in this state.\n"


def test_decayed_findings_have_their_reasons_and_no_consequences(
    indexing: Any, factai: Any
) -> None:
    corpus = observed(indexing)
    corpus.checkout.write("src/app.py", "def run():\n    return 2\n")

    lines = factai("findings", "--decayed").out.splitlines()

    assert lines[1:4] == [
        "    run is defined.",
        # The cited line is where it was: only what follows it changed.
        "    changed: src/app.py · citations in place",
        # Its lines are those of another state: the path alone.
        "    ↳ src/app.py   def run():",
    ]
    assert not any("→" in line for line in lines)


def test_decayed_finding_whose_cited_text_changed_has_no_sign(
    indexing: Any, factai: Any
) -> None:
    corpus = observed(indexing)
    corpus.checkout.write("src/app.py", "def run(now):\n    return 1\n")

    lines = factai("findings", "--decayed").out.splitlines()

    assert lines[1:3] == ["    run is defined.", "    changed: src/app.py"]


def test_claims_waiting_grouped_by_need_and_object(indexing: Any, factai: Any) -> None:
    observation = observed(indexing).observation

    lines = factai("findings", "--pending").out.splitlines()

    below = f"            {observation} · investigate · observation valid"
    assert lines == [
        lines[0],
        f'  A-{observation[2:]}.4  "The cache is cleared on every restart, as the guide says in …"',
        below,
        "precise_quote positions 2",
        f'  A-{observation[2:]}.3  "Both return one."',
        below,
        "source text_not_found",
        f'  A-{observation[2:]}.5  "Sessions are thread safe."',
        below,
        "3 pending claims",
    ]
    assert re.fullmatch(r"show docs/guide\.md::guide · ~[0-9,]+ tokens", lines[0])


def test_newest_observation_first_in_a_group(indexing: Any, factai: Any) -> None:
    corpus = indexing(FILES)
    names = []
    for question in ("First?", "Second?"):
        # A minute later each: at the same moment the order would be that of the names.
        corpus.moment += timedelta(minutes=1)
        made, _ = corpus.observe(
            question,
            ["main:src/app.py"],
            [
                indexing.answer(
                    {"statement": question, "citations": [{"quote": "nowhere"}]}
                )
            ],
        )
        observation, _ = corpus.accumulate(made)
        names.append(observation.id)

    lines = factai("findings", "--pending").out.splitlines()

    sources = [line.split()[0] for line in lines if line.endswith("observation valid")]
    assert len(sources) == 2
    assert names[1].startswith(sources[0]) and names[0].startswith(sources[1])


def test_all_adds_claims_of_decayed_observations_and_unreadable_elements(
    indexing: Any, factai: Any
) -> None:
    corpus = observed(indexing)
    corpus.checkout.write("src/app.py", "def run():\n    return 2\n")

    held = factai("findings", "--pending").out.splitlines()
    every = factai("findings", "--pending", "--all").out.splitlines()

    assert held == ["0 pending claims"]
    assert (
        f"            {corpus.observation} · investigate · observation decayed" in every
    )
    assert every[-4:] == [
        "unreadable",
        f'  {corpus.observation} #6  "{{"note":"not a claim"}}"',
        "             observation decayed",
        "3 pending claims",
    ]


@pytest.mark.parametrize(
    ("arguments", "said"),
    [
        (
            ("--decayed", "--pending"),
            "factai: --decayed and --pending show different lists; use one.",
        ),
        (("--decayed", "--all"), "factai: --all goes with --pending, or alone."),
    ],
)
def test_options_that_do_not_go_together_are_a_usage_error(
    indexing: Any, factai: Any, arguments: tuple[str, ...], said: str
) -> None:
    indexing(FILES)

    ran = factai("findings", *arguments)

    assert (ran.code, ran.out, ran.err) == (1, "", said + "\n")


def test_keywords_have_a_colour_of_their_own_in_a_terminal(
    indexing: Any, factai: Any
) -> None:
    observed(indexing)

    out = factai("findings", "--last", terminal=True).out

    assert "\x1b[35manswers\x1b[0m" in out
    assert "\x1b[35mreading\x1b[0m" in out
