"""`factai ask`: a question read on the units it starts from, and what the reply left."""

import json
import re
from typing import Any

from factai.providers import CompletionRequest, CompletionResponse, FinishReason

FILES = {
    "src/app.py": "def run():\n    return 1\n\n\ndef stop():\n    return 1\n",
    "docs/guide.md": "# Guide\n\nThe cache is cleared on every restart.\n",
}
CLAIMS = [
    {"statement": "stop is defined.", "citations": [{"quote": "def stop():"}]},
    {
        "statement": "run is defined.",
        "consequence": "It can be called.",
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
    {"statement": "Sessions are thread safe.", "citations": [{"quote": "nowhere"}]},
    {"note": "not a claim"},
]
HEADER = re.compile(
    r"factai ask · (O-[0-9a-f]{4,}) · state [0-9a-f]{12} · lens investigate 0\.1\.0"
    r" · input question · policy direct · [0-9,]+/[0-9,]+ tokens · local:test-model"
    r"( · reused 2026-11-14 09:30 UTC)?"
)


def ask(factai: Any, *arguments: str, **options: Any) -> Any:
    environment = {**factai.model_environment, **options.pop("environment", {})}
    return factai("ask", *arguments, environment=environment, **options)


def test_answer_shows_what_was_asked_the_findings_and_what_was_read(
    indexing: Any, factai: Any
) -> None:
    indexing(FILES)

    ran = ask(
        factai, "What is in app?", "--from", "app.py", replies=[factai.answer(*CLAIMS)]
    )

    lines = ran.out.splitlines()
    header = HEADER.fullmatch(lines[0])
    assert header is not None and header.group(2) is None
    observation = header.group(1)
    assert lines[1:3] == ["Question   What is in app?", "From       src/app.py"]
    assert lines[3] == ""
    assert re.fullmatch(r"\[F-[0-9a-f]{4,}\] answers · reading", lines[4])
    assert lines[5:8] == [
        "    run is defined.",
        f"    → (model, not verified · {observation}) It can be called.",
        "    ↳ src/app.py:1   def run():",
    ]
    assert re.fullmatch(r"\[F-[0-9a-f]{4,}\] reading", lines[8])
    assert lines[9:12] == [
        "    stop is defined.",
        "    ↳ src/app.py:5   def stop():",
        "",
    ]
    assert lines[12:] == [
        "Coverage   1 of 1 starting point read · 3 units read in full · 2 never shown",
        (
            'Pending    3 · show 1: "The cache is cleared on every restart, as the guide says in …"'
            ' → docs/guide.md::guide · precise_quote 1: "Both return one."'
            ' · source 1: "Sessions are thread safe."'
        ),
        "Unreadable 1",
    ]
    assert (ran.code, ran.err) == (0, "")


def test_the_same_question_on_the_same_text_is_shown_again_without_the_model(
    indexing: Any, factai: Any
) -> None:
    indexing(FILES)
    first = ask(
        factai, "What is in app?", "--from", "app.py", replies=[factai.answer(*CLAIMS)]
    )

    # No reply in the script: a request would end it.
    again = ask(factai, "What  is in app? ", "--from", "src/app.py", replies=[])

    first_header = HEADER.fullmatch(first.out.splitlines()[0])
    header = HEADER.fullmatch(again.out.splitlines()[0])
    assert first_header is not None and header is not None
    assert header.group(1) == first_header.group(1)
    assert header.group(2) == " · reused 2026-11-14 09:30 UTC"
    assert again.out.splitlines()[1:] == first.out.splitlines()[1:]
    assert again.code == 0


def test_fresh_asks_the_model_again_with_a_new_observation(
    indexing: Any, factai: Any
) -> None:
    indexing(FILES)
    first = ask(
        factai, "What is in app?", "--from", "app.py", replies=[factai.answer(*CLAIMS)]
    )

    again = ask(
        factai,
        "What is in app?",
        "--from",
        "app.py",
        "--fresh",
        replies=[factai.answer(*CLAIMS)],
    )

    named = [HEADER.fullmatch(ran.out.splitlines()[0]) for ran in (first, again)]
    assert all(header is not None for header in named)
    first_name, again_name = (header.group(1) for header in named if header)
    assert first_name != again_name
    assert "reused" not in again.out.splitlines()[0]


def test_unreadable_reply_ends_degraded_with_code_2(indexing: Any, factai: Any) -> None:
    indexing(FILES)

    # The first reply and the one to the request of correction.
    ran = ask(
        factai, "What is in app?", "--from", "app.py", replies=["not json", "nor this"]
    )

    lines = ran.out.splitlines()
    assert lines[-2:] == ["Unreadable 1", "Status     degraded (malformed_response)"]
    # A degraded observation has its line, and no message.
    assert (ran.code, ran.err) == (2, "")


def test_reply_cut_by_the_limit_says_how_many_claims_were_read(
    indexing: Any, factai: Any
) -> None:
    indexing(FILES)
    cut = (
        '{"answer": {"claims": [{"statement": "run is defined.",'
        ' "citations": [{"quote": "def run():"}]}, {"statement": "stop'
    )

    ran = ask(
        factai,
        "What is in app?",
        "--from",
        "app.py",
        replies=[CompletionResponse(cut, FinishReason.OUTPUT_LIMIT, "length")],
    )

    assert ran.out.splitlines()[-1] == (
        "Status     degraded (truncated: 1 claim read before the cut)"
    )
    assert ran.code == 2


def test_starting_points_are_written_by_the_end_of_their_key(
    indexing: Any, factai: Any
) -> None:
    indexing(FILES)

    ran = ask(
        factai,
        "What is defined?",
        "--from",
        "stop",
        "--from",
        "run",
        "--from",
        "app.py::run",
        replies=[factai.answer()],
    )

    # Each once, in the order of their keys.
    assert ran.out.splitlines()[2] == "From       src/app.py::run · src/app.py::stop"
    assert ran.out.splitlines()[-2].startswith("Coverage   2 of 2 starting points read")


def test_only_the_findings_of_this_observation_are_shown(
    indexing: Any, factai: Any
) -> None:
    indexing(FILES)
    run = {"statement": "run is defined.", "citations": [{"quote": "def run():"}]}
    stop = {"statement": "stop is defined.", "citations": [{"quote": "def stop():"}]}
    ask(factai, "Is run there?", "--from", "app.py::run", replies=[factai.answer(run)])

    ran = ask(
        factai,
        "Is stop there?",
        "--from",
        "app.py::stop",
        replies=[factai.answer(stop)],
    )

    statements = [
        line.strip() for line in ran.out.splitlines() if line.endswith(" defined.")
    ]
    assert statements == ["stop is defined."]


def test_long_question_is_shortened_in_the_console_and_kept_whole(
    indexing: Any, factai: Any
) -> None:
    indexing(FILES)
    question = "Why " + "really " * 70 + "?"

    shown = ask(factai, question, "--from", "app.py", replies=[factai.answer()])
    written = ask(factai, question, "--from", "app.py", "--format", "json")

    assert shown.out.splitlines()[1] == f"Question   {question[:300]}…"
    assert json.loads(written.out)["observation"]["input"]["question"] == question


def test_model_option_names_the_model_for_this_command(
    indexing: Any, factai: Any
) -> None:
    indexing(FILES)

    ran = ask(
        factai,
        "What is in app?",
        "--from",
        "app.py",
        "--model",
        "local:other:7b",
        replies=[factai.answer()],
    )

    assert ran.out.splitlines()[0].endswith(" tokens · local:other:7b")


def test_interrupted_by_the_person_writes_no_observation(
    indexing: Any, factai: Any
) -> None:
    indexing(FILES)

    class Interrupted:
        name = "interrupted"

        def complete(self, request: CompletionRequest) -> CompletionResponse:
            raise KeyboardInterrupt

    ran = ask(factai, "What is in app?", "--from", "app.py", provider=Interrupted())
    later = ask(
        factai, "What is in app?", "--from", "app.py", replies=[factai.answer()]
    )

    assert (ran.code, ran.out, ran.err) == (130, "", "factai: interrupted.\n")
    # Nothing was kept to reuse: the model is asked.
    assert "reused" not in later.out.splitlines()[0]


def test_question_and_model_text_never_drive_the_terminal(
    indexing: Any, factai: Any
) -> None:
    indexing(FILES)
    claim = {
        "statement": "run is \x1b]8;;http://x\x07defined\x1b[2J.",
        "citations": [{"quote": "def run():"}],
    }

    ran = ask(
        factai,
        "What \x1b[31mis\u202e in app?",
        "--from",
        "app.py",
        replies=[factai.answer(claim)],
        terminal=True,
    )

    assert "\x1b]8" not in ran.out and "\x1b[2J" not in ran.out
    assert "\x1b[31mis" not in ran.out and "\u202e" not in ran.out
    assert "run is \\x1b]8;;http://x\\x07defined\\x1b[2J." in ran.out


def test_a_secret_in_the_question_is_hidden_everywhere(
    indexing: Any, factai: Any, checkout: Any
) -> None:
    indexing(FILES)
    token = "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"

    shown = ask(
        factai,
        f"Is {token} used in app?",
        "--from",
        "app.py",
        replies=[factai.answer()],
    )
    written = ask(
        factai, f"Is {token} used in app?", "--from", "app.py", "--format", "json"
    )

    assert token not in shown.out + shown.err + written.out
    assert shown.out.splitlines()[1].startswith("Question   Is ‹reserved: ")
    assert token.encode() not in checkout.kept_bytes()


def test_the_log_holds_no_text_of_the_question_or_of_the_model(
    indexing: Any, factai: Any
) -> None:
    indexing(FILES)
    claim = {"statement": "MODEL-MARKER-73f1", "citations": [{"quote": "def run():"}]}

    ran = ask(
        factai,
        "QUESTION-MARKER-29c4?",
        "--from",
        "app.py",
        "-vv",
        replies=[factai.answer(claim)],
    )

    assert "MARKER" not in ran.err
    assert "ask" in ran.err


def test_the_pertinence_shown_is_the_one_of_this_question(
    indexing: Any, factai: Any
) -> None:
    indexing(FILES)
    run = {"statement": "run is defined.", "citations": [{"quote": "def run():"}]}
    stop = {"statement": "stop is defined.", "citations": [{"quote": "def stop():"}]}
    first = ask(
        factai,
        "What is in app?",
        "--from",
        "app.py",
        replies=[
            factai.answer(
                {**run, "pertinence": "answers"}, {**stop, "pertinence": "incidental"}
            )
        ],
    )

    # The same two facts, with the other one as the answer.
    second = ask(
        factai,
        "What does stop do?",
        "--from",
        "app.py",
        replies=[
            factai.answer(
                {**stop, "pertinence": "answers"}, {**run, "pertinence": "incidental"}
            )
        ],
    )

    header = HEADER.fullmatch(first.out.splitlines()[0])
    assert header is not None
    lines = second.out.splitlines()
    also = re.fullmatch(
        r"\[F-[0-9a-f]{4,}\] answers · reading · also (O-[0-9a-f]{4,})", lines[4]
    )
    assert also is not None and also.group(1).startswith(header.group(1))
    assert lines[5] == "    stop is defined."
    assert re.fullmatch(
        r"\[F-[0-9a-f]{4,}\] incidental · reading · also O-[0-9a-f]{4,}", lines[7]
    )
    assert lines[8] == "    run is defined."


def test_answers_says_when_no_finding_answers_the_question(
    indexing: Any, factai: Any
) -> None:
    indexing(FILES)
    run = {"statement": "run is defined.", "citations": [{"quote": "def run():"}]}
    waiting = {"statement": "It is fast.", "citations": [{"quote": "nowhere at all"}]}
    replies = {
        "Which database?": [{**run, "pertinence": "incidental"}],
        "Anything?": [],
        "Is it fast?": [{**waiting, "pertinence": "answers"}],
        "What is run?": [run],
        "What runs?": [{**run, "pertinence": "answers"}],
    }

    said = {
        question: [
            line
            for line in ask(
                factai, question, "--from", "app.py", replies=[factai.answer(*claims)]
            ).out.splitlines()
            if line.startswith("Answers")
        ]
        for question, claims in replies.items()
    }

    nothing = "Answers    0 · the model marked no claim as an answer to the question"
    assert said == {
        "Which database?": [nothing],
        "Anything?": [nothing],
        "Is it fast?": [
            "Answers    0 anchored · 1 pending · factai findings --pending"
        ],
        "What is run?": ["Answers    not marked · 1 claim without pertinence"],
        "What runs?": [],
    }


def test_answers_line_comes_after_coverage_and_the_claims_waiting(
    indexing: Any, factai: Any
) -> None:
    indexing(FILES)
    waiting = {"statement": "It is fast.", "citations": [{"quote": "nowhere at all"}]}

    lines = ask(
        factai, "Is it fast?", "--from", "app.py", replies=[factai.answer(waiting)]
    ).out.splitlines()

    assert lines[-3].startswith("Coverage   ")
    assert lines[-2].startswith("Pending    1 · ")
    assert lines[-1] == "Answers    not marked · 1 claim without pertinence"


def test_one_unit_read_is_written_in_the_singular(indexing: Any, factai: Any) -> None:
    indexing({**FILES, "notes.txt": "Deliveries leave at nine.\n"})

    ran = ask(factai, "When?", "--from", "notes.txt", replies=[factai.answer()])

    coverage = next(
        line for line in ran.out.splitlines() if line.startswith("Coverage")
    )
    assert coverage.startswith(
        "Coverage   1 of 1 starting point read · 1 unit read in full"
    )
