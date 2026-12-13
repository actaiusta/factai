"""The JSON of `factai ask`: the observation, its findings and claims, what was read."""

import json
from typing import Any

FILES = {"src/app.py": "def run():\n    return 1\n\n\ndef stop():\n    return 1\n"}
CLAIMS = [
    {
        "statement": "run is defined.",
        "citations": [{"quote": "def run():"}],
        "pertinence": "answers",
    },
    {"statement": "Sessions are thread safe.", "citations": [{"quote": "nowhere"}]},
    {"note": "not a claim"},
]
ENVELOPE = [
    "schema",
    "command",
    "state",
    "status",
    "observation",
    "findings",
    "verdict",
    "pending",
    "rejected",
    "unreadable",
    "coverage",
    "absences",
    "limits",
    "warnings",
    "data",
]
OBSERVATION = [
    "id",
    "state",
    "lens",
    "input",
    "policy",
    "budget",
    "model",
    "language",
    "run",
    "status",
    "created_at",
    "factai_version",
    "reused",
]


def ask_json(factai: Any, *arguments: str, **options: Any) -> tuple[int, Any]:
    ran = factai(
        "ask",
        "What is in app?",
        "--from",
        "app.py",
        "--format",
        "json",
        *arguments,
        environment=factai.model_environment,
        **options,
    )
    return ran.code, json.loads(ran.out)


def test_observation_with_its_findings_claims_and_coverage(
    indexing: Any, factai: Any
) -> None:
    indexing(FILES)

    code, written = ask_json(factai, replies=[factai.answer(*CLAIMS)])

    assert code == 0
    assert list(written) == ENVELOPE
    assert (written["command"], written["status"]) == (
        "ask",
        {"code": "complete", "cause": None},
    )
    observation = written["observation"]
    assert list(observation) == OBSERVATION
    assert observation["input"]["question"] == "What is in app?"
    assert observation["input"]["from"] == ["main:src/app.py"]
    assert observation["model"] == {
        "provider": "local",
        "name": "test-model",
        "temperature": "0",
        "max_output_tokens": 6000,
    }
    assert (observation["run"], observation["reused"]) == (1, False)
    assert observation["created_at"] == "2026-11-14T09:30:00Z"
    assert observation["status"] == {"code": "complete", "cause": None}
    (finding,) = written["findings"]
    assert (finding["statement"], finding["valid"]) == ("run is defined.", True)
    (claim,) = written["pending"]
    assert claim["statement"] == "Sessions are thread safe."
    assert (claim["observation"], claim["valid"]) == (observation["id"], True)
    assert written["unreadable"] == [
        {
            "observation": observation["id"],
            "number": 3,
            "text": '{"note":"not a claim"}',
            "valid": True,
        }
    ]
    assert written["coverage"] == {
        "read": 3,
        "not_read_budget": 0,
        "unavailable": 0,
        "excluded": 0,
        "never_shown": 0,
    }
    assert (written["limits"], written["data"], written["verdict"]) == ([], None, None)


def test_reused_observation_says_so(indexing: Any, factai: Any) -> None:
    indexing(FILES)
    ask_json(factai, replies=[factai.answer(*CLAIMS)])

    code, written = ask_json(factai, replies=[])

    assert code == 0
    assert written["observation"]["reused"] is True


def test_degraded_observation_has_its_envelope_and_code_2(
    indexing: Any, factai: Any
) -> None:
    indexing(FILES)

    code, written = ask_json(factai, replies=["not json", "nor this"])

    assert code == 2
    assert written["status"] == {"code": "degraded", "cause": "malformed_response"}
    assert written["unreadable"][0]["number"] == 0
