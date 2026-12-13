"""`factai findings` by observation: the index, one observation, all of them."""

import json
import re
from datetime import UTC, datetime
from typing import Any

import pytest

FILES = {
    "src/app.py": "def run():\n    return 1\n\n\ndef stop():\n    return 0\n",
    "docs/guide.md": "# Guide\n\nSettings are kept in a plain text file.\n",
}
RUN = {"statement": "run returns one.", "citations": [{"quote": "def run():"}]}
STOP = {"statement": "stop returns zero.", "citations": [{"quote": "def stop():"}]}
GUIDE = {
    "statement": "Settings are kept in a text file.",
    "citations": [{"quote": "Settings are kept in a plain text file."}],
}
NAME = r"O-[0-9a-f]{4,}"
FOOTER = [
    "Decayed    0 · factai findings --decayed",
    "Pending    0 · factai findings --pending",
]


def said(claim: dict[str, Any], pertinence: str | None = None, **more: Any) -> Any:
    return {**claim, **({"pertinence": pertinence} if pertinence else {}), **more}


def asked(
    factai: Any, checkout: Any, minute: int, question: str, start: str, *claims: Any
) -> str:
    """Ask at 09:<minute>; return the name of the observation as `ask` wrote it."""
    checkout.moment = datetime(2026, 11, 14, 9, minute, tzinfo=UTC)
    ran = factai(
        "ask",
        question,
        "--from",
        start,
        environment=factai.model_environment,
        replies=[factai.answer(*claims)],
    )
    assert ran.code == 0, ran.err
    found = re.match(rf"factai ask · ({NAME})", ran.out)
    assert found is not None
    return found.group(1)


def three(indexing: Any, factai: Any, checkout: Any) -> tuple[str, str, str]:
    """Two questions on the same two facts, each answering with the other's incidental
    one, then a question the text read does not answer."""
    indexing(FILES)
    first = asked(
        factai,
        checkout,
        0,
        "What is in app?",
        "app.py",
        said(RUN, "answers", consequence="It can be called."),
        said(STOP, "incidental"),
    )
    second = asked(
        factai,
        checkout,
        20,
        "What does stop do?",
        "app.py",
        said(STOP, "answers"),
        said(RUN, "incidental"),
    )
    third = asked(
        factai,
        checkout,
        40,
        "Which database does the service use?",
        "guide.md",
        said(GUIDE, "incidental"),
    )
    return first, second, third


def test_index_has_a_row_for_each_valid_observation_oldest_first(
    indexing: Any, factai: Any, checkout: Any
) -> None:
    first, second, third = three(indexing, factai, checkout)

    lines = factai("findings").out.splitlines()

    assert lines[3:] == FOOTER
    rows = [
        re.fullmatch(
            rf"({NAME}) +(2026-11-14 09:[0-9]{{2}} UTC) +(.+?) +(\".*\")", line
        )
        for line in lines[:3]
    ]
    assert all(rows)
    for row, name in zip(rows, (first, second, third), strict=True):
        assert row is not None and row.group(1).startswith(name)
    assert [row.group(2) for row in rows if row] == [
        "2026-11-14 09:00 UTC",
        "2026-11-14 09:20 UTC",
        "2026-11-14 09:40 UTC",
    ]
    assert [row.group(3) for row in rows if row] == [
        "new 2 · known 0",
        "new 0 · known 2",
        "new 1 · known 0 · no answer",
    ]
    assert [row.group(4) for row in rows if row] == [
        '"What is in app?"',
        '"What does stop do?"',
        '"Which database does the service use?"',
    ]
    # Each part starts at one column, three spaces after the longest before it.
    names = max(len(row.group(1)) for row in rows if row)
    counts = len("new 1 · known 0 · no answer")
    for line in lines[:3]:
        assert line[names : names + 3] == "   "
        assert line[names + 3 :].startswith("2026-11-14")
        assert line[names + 3 + 20 + 3 + counts : names + 3 + 20 + 3 + counts + 3] == (
            "   "
        )
        assert line[names + 3 + 20 + 3 + counts + 3] == '"'


def test_a_long_question_is_cut_at_60_characters_in_the_index(
    indexing: Any, factai: Any, checkout: Any
) -> None:
    indexing(FILES)
    question = (
        "When a request is sent to another host, which headers are removed, and where?"
    )
    asked(factai, checkout, 0, question, "app.py", said(RUN, "answers"))

    (row, *_) = factai("findings").out.splitlines()

    assert row.endswith(f'"{question[:60]}…"')


def test_index_without_valid_observations_says_so(indexing: Any, factai: Any) -> None:
    indexing(FILES)

    assert factai("findings").out.splitlines() == [
        "No valid observation in this state.",
        *FOOTER,
    ]


def test_a_decayed_observation_leaves_the_index(
    indexing: Any, factai: Any, checkout: Any
) -> None:
    _first, _second, third = three(indexing, factai, checkout)
    checkout.write("src/app.py", "def run():\n    return 2\n")

    lines = factai("findings").out.splitlines()

    assert len(lines) == 3
    assert lines[0].startswith(third[:6])
    assert lines[0].endswith(
        'new 1 · known 0 · no answer   "Which database does the service use?"'
    )
    assert lines[1:] == [
        "Decayed    2 · factai findings --decayed",
        "Pending    0 · factai findings --pending",
    ]


def test_one_observation_shows_its_findings_with_its_pertinence_and_the_others(
    indexing: Any, factai: Any, checkout: Any
) -> None:
    first, second, _ = three(indexing, factai, checkout)

    lines = factai("findings", second).out.splitlines()

    assert re.fullmatch(
        rf"Observation ({NAME}) · 2026-11-14 09:20 UTC · observation valid · complete",
        lines[0],
    )
    assert lines[1:4] == ["Question   What does stop do?", "From       src/app.py", ""]
    # This question took stop as its answer, run as noticed: so, though the first
    # question answered with run.
    also = re.fullmatch(
        rf"\[F-[0-9a-f]{{4,}}\] answers · reading · also ({NAME})", lines[4]
    )
    assert also is not None and also.group(1).startswith(first)
    assert lines[5:7] == ["    stop returns zero.", "    ↳ src/app.py:5   def stop():"]
    assert re.fullmatch(
        rf"\[F-[0-9a-f]{{4,}}\] incidental · reading · also {NAME}", lines[7]
    )
    assert lines[8] == "    run returns one."
    assert re.fullmatch(
        rf"    → \(model, not verified · {NAME}\) It can be called\.", lines[9]
    )
    assert lines[10:] == ["    ↳ src/app.py:1   def run():"]


def test_last_is_the_newest_valid_observation_with_the_answers_line(
    indexing: Any, factai: Any, checkout: Any
) -> None:
    *_, third = three(indexing, factai, checkout)

    last = factai("findings", "--last").out
    lines = last.splitlines()

    assert last == factai("findings", third).out
    assert re.fullmatch(
        rf"Observation {NAME} · 2026-11-14 09:40 UTC · observation valid · complete",
        lines[0],
    )
    assert lines[1:4] == [
        "Question   Which database does the service use?",
        "From       docs/guide.md",
        "",
    ]
    assert re.fullmatch(r"\[F-[0-9a-f]{4,}\] incidental · reading", lines[4])
    assert lines[5:] == [
        "    Settings are kept in a text file.",
        "    ↳ docs/guide.md:3   Settings are kept in a plain text file.",
        "Answers    0 · the model marked no claim as an answer to the question",
    ]


def test_an_observation_with_no_finding_says_so(
    indexing: Any, factai: Any, checkout: Any
) -> None:
    indexing(FILES)
    name = asked(factai, checkout, 0, "Anything?", "app.py")

    lines = factai("findings", name).out.splitlines()

    assert lines[3:] == [
        "",
        "No finding.",
        "Answers    0 · the model marked no claim as an answer to the question",
    ]


def test_an_observation_with_claims_waiting_counts_them(
    indexing: Any, factai: Any, checkout: Any
) -> None:
    indexing(FILES)
    waiting = {"statement": "It is fast.", "citations": [{"quote": "nowhere at all"}]}
    name = asked(
        factai, checkout, 0, "What is in app?", "app.py", said(waiting, "answers")
    )

    lines = factai("findings", name).out.splitlines()
    (row, *_) = factai("findings").out.splitlines()

    assert lines[3:] == [
        "",
        "Pending    1",
        "Answers    0 anchored · 1 pending · factai findings --pending",
    ]
    assert "new 0 · known 0 · pending 1 · no answer" in row


def test_a_decayed_observation_by_its_name_says_what_decayed(
    indexing: Any, factai: Any, checkout: Any
) -> None:
    first, _, _ = three(indexing, factai, checkout)
    checkout.write("src/app.py", "def run():\n    return 2\n")

    lines = factai("findings", first).out.splitlines()

    assert re.fullmatch(
        rf"Observation {NAME} · 2026-11-14 09:00 UTC · observation decayed · complete",
        lines[0],
    )
    assert lines[3:] == [
        "",
        "No finding.",
        "Decayed    2 · factai findings --decayed",
    ]


def test_all_writes_each_finding_whole_under_the_first_observation(
    indexing: Any, factai: Any, checkout: Any
) -> None:
    first, _second, _third = three(indexing, factai, checkout)

    lines = factai("findings", "--all").out.splitlines()

    groups = [
        index for index, line in enumerate(lines) if line.startswith("Observation ")
    ]
    assert len(groups) == 3
    assert lines[groups[1] - 1] == lines[groups[2] - 1] == ""
    whole = lines[groups[0] : groups[1] - 1]
    assert re.fullmatch(
        r"\[F-[0-9a-f]{4,}\] answers · reading · also " + NAME, whole[4]
    )
    assert whole[5] == "    run returns one."
    confirmed = lines[groups[1] + 4 : groups[2] - 1]
    seen = re.fullmatch(rf"\[F-[0-9a-f]{{4,}}\] answers · see ({NAME})", confirmed[0])
    assert seen is not None and seen.group(1).startswith(first)
    assert confirmed[1] == "    stop returns zero."
    assert re.fullmatch(rf"\[F-[0-9a-f]{{4,}}\] incidental · see {NAME}", confirmed[2])
    assert confirmed[3:] == ["    run returns one."]
    assert lines[-3:] == ["", *FOOTER]


def test_findings_json_has_the_observations_shown(
    indexing: Any, factai: Any, checkout: Any
) -> None:
    three(indexing, factai, checkout)

    index = json.loads(factai("findings", "--format", "json").out)
    every = json.loads(factai("findings", "--all", "--format", "json").out)
    last = json.loads(factai("findings", "--last", "--format", "json").out)

    assert index["findings"] == []
    assert list(index["data"]) == ["valid", "decayed", "pending", "observations"]
    assert (index["data"]["valid"], index["data"]["decayed"]) == (3, 0)
    rows = index["data"]["observations"]
    assert [list(row) for row in rows] == [
        [
            "id",
            "created_at",
            "valid",
            "status",
            "question",
            "from",
            "new",
            "known",
            "pending",
            "answered",
            "findings",
        ]
    ] * 3
    assert [row["created_at"] for row in rows] == [
        "2026-11-14T09:00:00Z",
        "2026-11-14T09:20:00Z",
        "2026-11-14T09:40:00Z",
    ]
    assert rows[1]["question"] == "What does stop do?"
    assert rows[1]["from"] == ["main:src/app.py"]
    assert [(row["new"], row["known"], row["answered"]) for row in rows] == [
        (2, 0, True),
        (0, 2, True),
        (1, 0, False),
    ]
    assert [row["status"] for row in rows] == [{"code": "complete", "cause": None}] * 3
    assert rows[1]["findings"] == list(reversed(rows[0]["findings"]))
    # With --all each finding once, under its first observation.
    assert [one["id"] for one in every["findings"]] == [
        *rows[0]["findings"],
        *rows[2]["findings"],
    ]
    assert every["data"]["observations"] == rows
    assert [one["id"] for one in last["findings"]] == rows[2]["findings"]
    assert last["data"]["observations"] == rows[2:]


def test_a_name_that_is_no_observation_is_a_usage_error(
    indexing: Any, factai: Any, checkout: Any
) -> None:
    three(indexing, factai, checkout)
    finding = json.loads(factai("findings", "--last", "--format", "json").out)[
        "findings"
    ][0]["id"]

    for written in (finding, "app.py"):
        ran = factai("findings", written)
        assert (ran.code, ran.out) == (1, "")
        assert ran.err == (
            "factai: findings takes the name of an observation, O-….\n"
            "List the observations with factai findings.\n"
        )
    unknown = factai("findings", "O-ffffffff")
    assert unknown.code == 1
    assert unknown.err.startswith("factai: no name of the archive starts so.\n")


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        (
            ("NAME", "--last"),
            "factai: an observation, --last and --all are different forms; use one.",
        ),
        (
            ("NAME", "--all"),
            "factai: an observation, --last and --all are different forms; use one.",
        ),
        (
            ("--last", "--all"),
            "factai: an observation, --last and --all are different forms; use one.",
        ),
        (("NAME", "--decayed"), "factai: --decayed and --pending take no observation."),
        (
            ("--last", "--pending"),
            "factai: --decayed and --pending take no observation.",
        ),
        (("--all", "--decayed"), "factai: --all goes with --pending, or alone."),
    ],
)
def test_forms_that_do_not_go_together_are_a_usage_error(
    indexing: Any,
    factai: Any,
    checkout: Any,
    arguments: tuple[str, ...],
    message: str,
) -> None:
    first, _, _ = three(indexing, factai, checkout)

    ran = factai("findings", *(first if one == "NAME" else one for one in arguments))

    assert (ran.code, ran.out, ran.err) == (1, "", message + "\n")


def test_a_question_never_drives_the_terminal_in_the_index(
    indexing: Any, factai: Any, checkout: Any
) -> None:
    indexing(FILES)
    asked(
        factai,
        checkout,
        0,
        "Is \x1b[31mred\u202e here?",
        "app.py",
        said(RUN, "answers"),
    )

    out = factai("findings", terminal=True).out

    assert "\x1b[31mred" not in out and "\u202e" not in out


def test_last_without_valid_observations_says_so(indexing: Any, factai: Any) -> None:
    indexing(FILES)

    assert factai("findings", "--last").out == "No valid observation in this state.\n"


def test_an_observation_that_is_not_complete_has_no_answers_line(
    indexing: Any, factai: Any, checkout: Any
) -> None:
    indexing(FILES)
    checkout.moment = datetime(2026, 11, 14, 9, 0, tzinfo=UTC)
    # The first reply and the one to the request of correction.
    ran = factai(
        "ask",
        "What is in app?",
        "--from",
        "app.py",
        environment=factai.model_environment,
        replies=["not json", "nor this"],
    )
    assert ran.code == 2

    lines = factai("findings", "--last").out.splitlines()
    (row, *_) = factai("findings").out.splitlines()

    assert re.fullmatch(
        rf"Observation {NAME} · 2026-11-14 09:00 UTC · observation valid"
        r" · degraded \(malformed_response\)",
        lines[0],
    )
    assert lines[3:] == ["", "No finding."]
    assert "no answer" not in row
    assert re.search(r"   new 0 · known 0 · degraded \(malformed_response\)   \"", row)
    (shown,) = json.loads(factai("findings", "--format", "json").out)["data"][
        "observations"
    ]
    assert shown["status"] == {"code": "degraded", "cause": "malformed_response"}


def test_the_index_says_the_outcome_of_an_observation_not_complete(
    indexing: Any, factai: Any, checkout: Any
) -> None:
    """Interrupted before the model was asked, it is not a question without facts."""
    indexing({**FILES, "logs/orders.log": "order late\n" * 900})
    first = asked(
        factai, checkout, 0, "What is in app?", "app.py", said(RUN, "answers")
    )
    checkout.moment = datetime(2026, 11, 14, 9, 20, tzinfo=UTC)
    ran = factai(
        "ask",
        "How many orders were late?",
        "--from",
        "orders.log",
        environment={
            **factai.model_environment,
            "FACTAI_MODEL_CONTEXT_TOKENS": "8192",
        },
    )
    assert ran.code == 2

    lines = factai("findings").out.splitlines()

    counts = len("new 0 · known 0 · interrupted (budget)")
    assert lines[0] == (
        f"{first}   2026-11-14 09:00 UTC   {'new 1 · known 0'.ljust(counts)}"
        '   "What is in app?"'
    )
    assert re.fullmatch(
        rf"{NAME}   2026-11-14 09:20 UTC   new 0 · known 0 · interrupted \(budget\)"
        r'   "How many orders were late\?"',
        lines[1],
    )
