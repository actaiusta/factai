"""`factai-dev replay`: observations worked out again from their replies, and what changed."""

import json
import re
import sqlite3
from pathlib import Path
from typing import Any

FILES = {
    "src/app.py": (
        "class Session:\n"
        "    def send(self, request):\n"
        "        return self.adapter.send(request)\n"
        "\n"
        "    def close(self):\n"
        "        self.adapter.close()\n"
    ),
    "notes.txt": "Nothing here.\n",
}
CLAIMS = [
    {
        "statement": "send() passes the request on.",
        "citations": [{"quote": "return self.adapter.send(request)"}],
        "pertinence": "answers",
    },
    "not a claim",
    # Shown twice in send(): its own name, and the call it makes.
    {"statement": "Two places.", "citations": [{"quote": "send"}]},
    {"statement": "Nowhere.", "citations": [{"quote": "raise Error"}]},
]
NAME = re.compile(r"O-[0-9a-f]{4,}")


def observe(checkout: Any, factai: Any, question: str = "What does send do?") -> str:
    """Make one observation and return its name, as the console writes it."""
    for path, content in FILES.items():
        checkout.write(path, content)
    checkout.commit()
    asked = factai(
        "ask",
        question,
        "--from",
        "Session.send",
        environment=factai.model_environment,
        replies=[factai.answer(*CLAIMS)],
    )
    assert asked.code == 0
    found = NAME.search(asked.out)
    assert found is not None
    return found.group()


def database(checkout: Any) -> Path:
    (folder,) = (checkout.data / "factai" / "corpora").iterdir()
    return folder / "factai.db"


def change(checkout: Any, *statements: str) -> None:
    """Change the archive as a later version of the anchoring would have recorded it."""
    connection = sqlite3.connect(database(checkout))
    with connection:
        for statement in statements:
            connection.execute(statement)
    connection.close()


def test_observation_replayed_as_recorded_is_identical_with_its_counts(
    checkout: Any, factai: Any, factai_dev: Any
) -> None:
    name = observe(checkout, factai)

    ran = factai_dev("replay", name, "--from-answers")

    assert ran.code == 0
    assert ran.err == ""
    assert ran.out.splitlines() == [
        "Replay     from answers · 1 observation · 1 identical",
        f"{name}     identical · 4 elements",
        "Claims     anchored 1 → 1 · pending 2 → 2 · unreadable 1 → 1",
        "Needs      precise_quote positions 1 → 1 · source text_not_found 1 → 1",
        "Findings   lost 0 · gained 0 · unchanged 1",
    ]


def test_what_the_replay_changes_is_said_field_by_field_with_its_effect(
    checkout: Any, factai: Any, factai_dev: Any
) -> None:
    name = observe(checkout, factai)
    change(
        checkout,
        "UPDATE claims SET state = 'anchored', needs = '[]' WHERE number = 3",
    )

    ran = factai_dev("replay", "--all", "--from-answers")

    assert ran.code == 2
    lines = ran.out.splitlines()
    assert lines[:2] == [
        "Replay     from answers · 1 observation · 1 differs",
        f"{name}     1 of 4 elements differ: 3",
    ]
    assert lines[2].split() == ["3", "/state", '"anchored"', "→", '"pending"']
    assert lines[3].split()[0] == "/needs/0"
    assert "Changes    anchored → pending 1" in lines

    document = json.loads(
        factai_dev("replay", "--all", "--from-answers", "--format", "json").out
    )
    assert document["schema"] == "factai-dev/1"
    (observation,) = document["observations"]
    assert observation["outcome"] == "differs"
    assert observation["differing"] == [3]
    assert observation["changes"][0] == {
        "element": 3,
        "path": "/state",
        "recorded": "anchored",
        "replayed": "pending",
    }
    # Absent on the recorded side: the key is not written.
    assert "recorded" not in observation["changes"][1]
    assert document["totals"]["transitions"] == [
        {"from": "anchored", "to": "pending", "count": 1}
    ]
    assert observation["claims"]["recorded"]["anchored"] == 2
    assert observation["claims"]["replayed"]["anchored"] == 1


def test_changes_of_an_observation_hidden_by_other_rules_keep_their_paths_not_their_texts(
    checkout: Any, factai: Any, factai_dev: Any
) -> None:
    observe(checkout, factai)
    change(
        checkout,
        "UPDATE claims SET statement = 'Changed by hand.' WHERE number = 1",
        "UPDATE readings SET rules_fingerprint = 'earlier'",
    )

    ran = factai_dev("replay", "--all", "--from-answers")
    document = json.loads(
        factai_dev("replay", "--all", "--from-answers", "--format", "json").out
    )

    assert ran.code == 2
    assert "/statement" in ran.out
    assert "(text withheld: recorded with earlier protection rules)" in ran.out
    for text in ("Changed by hand.", "send() passes the request on."):
        assert text not in ran.out
        assert text not in json.dumps(document, ensure_ascii=False)
    (observation,) = document["observations"]
    assert observation["changes"] == [
        {
            "element": 1,
            "path": "/statement",
            "recorded": None,
            "replayed": None,
            "withheld": "protection",
        }
    ]


def test_observation_of_a_state_now_read_otherwise_is_counted_not_replayed(
    checkout: Any, factai: Any, factai_dev: Any
) -> None:
    name = observe(checkout, factai)
    # A later version reads the state otherwise: one document is no longer readable.
    change(
        checkout,
        "INSERT INTO doc_obscured SELECT bytes_fingerprint, path, producer, 'later',"
        " format, format_reason, 0, NULL, NULL, NULL FROM doc_obscured"
        " WHERE path = CAST('notes.txt' AS BLOB)",
        "UPDATE state_documents SET readable = 0, obscured_fingerprint = NULL"
        " WHERE path = CAST('notes.txt' AS BLOB)",
    )

    ran = factai_dev("replay", "--all", "--from-answers")

    assert ran.code == 2
    assert ran.out.splitlines()[:2] == [
        "Replay     from answers · 1 observation · 1 read otherwise",
        f"{name}     read otherwise: not replayed",
    ]


def test_several_observations_each_have_their_outcome_and_add_to_the_totals(
    checkout: Any, factai: Any, factai_dev: Any
) -> None:
    first = observe(checkout, factai)
    second = observe(checkout, factai, "Where does send go?")

    ran = factai_dev("replay", second, first, second, "--from-answers")

    assert ran.code == 0
    lines = ran.out.splitlines()
    assert lines[:3] == [
        "Replay     from answers · 2 observations · 2 identical",
        f"{second}     identical · 4 elements",
        f"{first}     identical · 4 elements",
    ]
    assert "Findings   lost 0 · gained 0 · unchanged 2" in lines


def test_replay_reads_the_archive_only_and_indexes_nothing(
    checkout: Any, factai: Any, factai_dev: Any
) -> None:
    name = observe(checkout, factai)
    # The working folder moves on: an indexed state would be a new row.
    checkout.write("src/app.py", "def other():\n    return 2\n")
    before = database(checkout).read_bytes()
    states = "SELECT count(*) FROM states"
    connection = sqlite3.connect(database(checkout))
    (counted,) = connection.execute(states).fetchone()
    connection.close()

    ran = factai_dev("replay", name, "--from-answers")

    assert ran.code == 0
    connection = sqlite3.connect(database(checkout))
    assert connection.execute(states).fetchone() == (counted,)
    connection.close()
    assert database(checkout).read_bytes() == before


def test_repository_without_an_archive_has_nothing_to_replay_and_gets_no_archive(
    checkout: Any, factai_dev: Any
) -> None:
    for path, content in FILES.items():
        checkout.write(path, content)
    checkout.commit()

    ran = factai_dev("replay", "--all", "--from-answers")

    assert ran.code == 1
    assert ran.out == ""
    assert ran.err == (
        "factai: this repository has no archive, so no observation to replay.\n"
        "Ask a question in it first with factai ask.\n"
    )
    assert not checkout.data.exists()


def test_command_lines_replay_does_not_take_are_usage_errors(
    checkout: Any, factai: Any, factai_dev: Any
) -> None:
    name = observe(checkout, factai)
    refused = {
        ("replay", name): "factai: replay needs --from-answers: this version replays"
        " from the answers only.\n",
        ("replay", "--from-answers"): "factai: name the observations to replay,"
        " or write --all.\n",
        ("replay", name, "--all", "--from-answers"): "factai: name the observations"
        " to replay, or write --all; not both.\n",
        ("replay", "F-abcd", "--from-answers"): "factai: replay takes observations,"
        " such as O-3c1a.\n",
        ("replay", "O-0000", "--from-answers"): "factai: no name of the archive"
        " starts so.\n",
        ("replay", "--from-answers", "--all", "--format", "md"): "factai: --format"
        " must be console or json.\n",
        (): "factai: the commands are replay.\n",
    }

    for arguments, first_line in refused.items():
        ran = factai_dev(*arguments)
        assert (ran.code, ran.out) == (1, ""), arguments
        assert ran.err.startswith(first_line), arguments


def test_json_of_an_observation_read_otherwise_names_the_two_structures(
    checkout: Any, factai: Any, factai_dev: Any
) -> None:
    name = observe(checkout, factai)
    change(
        checkout,
        "INSERT INTO doc_obscured SELECT bytes_fingerprint, path, producer, 'later',"
        " format, format_reason, 0, NULL, NULL, NULL FROM doc_obscured"
        " WHERE path = CAST('notes.txt' AS BLOB)",
        "UPDATE state_documents SET readable = 0, obscured_fingerprint = NULL"
        " WHERE path = CAST('notes.txt' AS BLOB)",
    )

    ran = factai_dev("replay", "--all", "--from-answers", "--format", "json")

    assert ran.code == 2
    document = json.loads(ran.out)
    (observation,) = document["observations"]
    assert observation["id"].startswith(name)
    assert observation["outcome"] == "read_otherwise"
    assert set(observation["structure"]) == {"recorded", "now"}
    assert observation["structure"]["recorded"] != observation["structure"]["now"]
    assert document["totals"]["read_otherwise"] == 1


def test_field_the_replay_no_longer_gives_is_written_without_its_replayed_side(
    checkout: Any, factai: Any, factai_dev: Any
) -> None:
    observe(checkout, factai)
    # Recorded twice, worked out once: the second need is gone in the replay.
    change(
        checkout,
        "UPDATE claims SET needs = json_insert(needs, '$[#]', json_extract(needs, '$[0]'))"
        " WHERE number = 4",
    )

    ran = factai_dev("replay", "--all", "--from-answers", "--format", "json")

    assert ran.code == 2
    (observation,) = json.loads(ran.out)["observations"]
    assert observation["changes"] == [
        {
            "element": 4,
            "path": "/needs/1",
            "recorded": {"kind": "source", "detail": "text_not_found"},
        }
    ]
