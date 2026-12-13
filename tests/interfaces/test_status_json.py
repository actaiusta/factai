"""The JSON of `factai status`: the envelope of every command, and the summary in `data`."""

import json
from pathlib import Path
from typing import Any

FILES = {
    "src/app.py": "def run():\n    return 1\n",
    "notes.md": "# Notes\n\nNothing.\n",
    "poetry.lock": "[[package]]\n",
}
FIELDS = [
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


def test_envelope_has_every_field_in_order_and_the_summary_of_the_state(
    indexing: Any, factai: Any
) -> None:
    corpus = indexing(FILES)

    envelope = json.loads(factai("status", "--format", "json").out)

    assert list(envelope) == FIELDS
    assert envelope["state"] == {
        "id": corpus.state.id,
        "revision": corpus.state.revision,
        "uncommitted": None,
    }
    assert envelope["observation"] is None
    assert envelope["verdict"] is None
    assert envelope["coverage"] is None
    for listed in ("findings", "pending", "rejected", "unreadable", "absences"):
        assert envelope[listed] == []
    assert envelope["data"] == {
        "archive": str(corpus.archive.folder),
        "documents": {
            "total": 2,
            "formats": {"markdown": 1, "python": 1},
            "excluded": {"total": 1, "reasons": {"lockfile": 1}},
            "not_readable": 0,
            "not_documents": {"total": 0, "reasons": {}},
        },
        "knowledge": {"valid": 0, "decayed": 0, "pending": 0},
        "decayed": [],
        "exposure": [],
    }


def test_json_is_ascii_and_gives_back_every_character_as_it_is(
    indexing: Any, factai: Any, tmp_path: Path
) -> None:
    indexing(FILES)
    # A data folder of the user with a character that deletes and one that reorders.
    data = tmp_path / "data\x7f\u202e"

    ran = factai("status", "--format", "json", environment={"XDG_DATA_HOME": str(data)})

    assert ran.code == 0
    assert all(" " <= character <= "~" or character == "\n" for character in ran.out)
    assert json.loads(ran.out)["data"]["archive"].startswith(str(data))


def test_decayed_finding_has_its_whole_name_and_whole_keys(
    indexing: Any, factai: Any
) -> None:
    corpus = indexing(FILES)
    claim = {"statement": "run returns 1.", "citations": [{"quote": "return 1"}]}
    observed, _ = corpus.observe("What?", ["main:src/app.py"], [indexing.answer(claim)])
    _, anchored = corpus.accumulate(observed)
    corpus.checkout.write("src/app.py", "def run():\n    return 2\n")

    data = json.loads(factai("status", "--format", "json").out)["data"]

    (finding,) = anchored.findings
    assert data["knowledge"] == {"valid": 0, "decayed": 1, "pending": 0}
    assert data["decayed"] == [
        {
            "id": finding.id,
            "reasons": [{"reason": "changed", "unit": "main:src/app.py"}],
            # The cited line now returns 2.
            "cited_in_place": False,
        }
    ]
