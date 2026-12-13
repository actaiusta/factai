"""The JSON of `factai findings`: the form of a finding, of a claim waiting, of an unreadable element."""

import json
from typing import Any

FILES = {"src/app.py": "def run():\n    return 1\n\n\ndef stop():\n    return 1\n"}
CLAIMS = [
    {
        "statement": "run is defined.",
        "citations": [{"quote": "def run():"}],
        "pertinence": "answers",
    },
    {
        "statement": "Sessions are thread safe.",
        "citations": [{"quote": "nowhere at all"}],
    },
    # Cited at two places: it waits for a quote that names one.
    {"statement": "Both return one.", "citations": [{"quote": "return 1"}]},
    {"note": "not a claim"},
]
FINDING = [
    "id",
    "statement",
    "anchors",
    "evidence",
    "relations",
    "support",
    "supports",
    "proposals",
    "first_seen",
    "valid",
    "places",
]
CLAIM = [
    "id",
    "observation",
    "number",
    "turn",
    "statement",
    "consequence",
    "citations",
    "state",
    "needs",
    "pertinence",
    "classification",
    "finding",
    "valid",
]


def observed(indexing: Any) -> Any:
    corpus = indexing(FILES)
    made, _ = corpus.observe("What?", ["main:src/app.py"], [indexing.answer(*CLAIMS)])
    corpus.accumulate(made)
    return corpus


def test_findings_that_hold_in_the_form_of_a_finding_with_the_counts_in_data(
    indexing: Any, factai: Any
) -> None:
    observed(indexing)

    envelope = json.loads(factai("findings", "--all", "--format", "json").out)

    (finding,) = envelope["findings"]
    assert list(finding) == FINDING
    assert finding["valid"] is True
    assert finding["anchors"][0]["text"] == "def run():"
    assert envelope["pending"] == envelope["unreadable"] == []
    counts = {key: envelope["data"][key] for key in ("valid", "decayed", "pending")}
    assert counts == {"valid": 1, "decayed": 0, "pending": 2}


def test_decayed_findings_say_why(indexing: Any, factai: Any) -> None:
    corpus = observed(indexing)
    corpus.checkout.write("src/app.py", "def run():\n    return 2\n")

    envelope = json.loads(factai("findings", "--decayed", "--format", "json").out)

    (finding,) = envelope["findings"]
    assert list(finding) == [*FINDING, "reasons", "cited_in_place"]
    assert finding["valid"] is False
    assert finding["reasons"] == [{"reason": "changed", "unit": "main:src/app.py"}]
    assert finding["cited_in_place"] is True


def test_claims_waiting_in_the_form_of_their_record_in_the_order_of_the_console(
    indexing: Any, factai: Any
) -> None:
    observed(indexing)

    pending = json.loads(factai("findings", "--pending", "--format", "json").out)[
        "pending"
    ]

    assert [list(claim) for claim in pending] == [CLAIM, CLAIM]
    # precise_quote comes before source in the table of needs.
    assert [claim["number"] for claim in pending] == [3, 2]
    assert pending[0]["needs"] == [
        {"kind": "precise_quote", "detail": "positions", "count": 2}
    ]


def test_unreadable_elements_only_with_all(indexing: Any, factai: Any) -> None:
    observed(indexing)

    without = json.loads(factai("findings", "--pending", "--format", "json").out)
    every = json.loads(factai("findings", "--pending", "--all", "--format", "json").out)

    assert without["unreadable"] == []
    (element,) = every["unreadable"]
    assert element == {
        "observation": element["observation"],
        "number": 4,
        "text": '{"note":"not a claim"}',
        "valid": True,
    }
    assert element["observation"].startswith("O-")
