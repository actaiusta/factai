"""Tests of the identity of a finding: the same fact with the same anchors is one finding."""

import hashlib
import json
import unicodedata
from typing import Any

from factai.findings import ClaimState

APP = """class Session:
    def send(self, request):
        return self.adapter.send(request)

    def close(self):
        self.adapter.close()
"""
SEND = "main:src/app.py::Session.send"
CLOSE = "main:src/app.py::Session.close"
START = ["main:src/app.py"]
STATEMENT = "send() passes the request to the adapter."
QUOTE = "return self.adapter.send(request)"


def claim(statement: str, *quotes: str, **more: object) -> dict[str, object]:
    return {
        "statement": statement,
        "citations": [{"quote": quote} for quote in quotes],
        **more,
    }


def findings_of(indexing: Any, *claims: object, files: Any = None) -> list[str | None]:
    """Give a reply with these claims and return the finding each produced."""
    corpus = indexing(files)
    observed, _ = corpus.observe("What?", START, [indexing.answer(*claims)])
    return [one.finding for one in corpus.anchor(observed).claims]


def fingerprint(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def test_identifier_is_derived_from_the_fact_and_from_the_texts_it_is_anchored_to(
    indexing: Any,
) -> None:
    """Five anchors: their order in the reply, or in a set, would rarely be the sorted one."""
    cited = {
        QUOTE: SEND,
        "self.adapter.close()": CLOSE,
        "def send(self, request):": SEND,
        "def close(self):": CLOSE,
        "class Session:": "main:src/app.py::Session",
    }
    described = {
        "statement": STATEMENT,
        "anchors": sorted(
            ["main", unit, fingerprint(text)] for text, unit in cited.items()
        ),
        "evidence": [],
    }
    canonical = json.dumps(described, sort_keys=True, separators=(",", ":"))

    (found,) = findings_of(
        indexing, claim(STATEMENT, *cited), files={"src/app.py": APP}
    )

    assert found == "F-" + fingerprint(canonical)[:12]


def test_same_fact_with_the_same_anchors_is_one_finding_however_it_is_written(
    indexing: Any,
) -> None:
    """What no anchor verifies, and how the citation was copied, do not make another fact."""
    spelled = unicodedata.normalize("NFD", "send() passes the request to the adápter.")
    composed = unicodedata.normalize("NFC", spelled)

    found = findings_of(
        indexing,
        claim(STATEMENT, QUOTE, "self.adapter.close()"),
        claim(
            "  " + STATEMENT.replace(" ", "\n\t") + " ", "self.adapter.close()", QUOTE
        ),
        claim(
            STATEMENT,
            "return   self.adapter.send(request)",
            "self.adapter.close()",
            QUOTE,
        ),
        claim(STATEMENT, QUOTE, "self.adapter.close()", consequence="Nothing to fix."),
        claim(STATEMENT, QUOTE, "self.adapter.close()", pertinence="incidental"),
        claim(spelled, QUOTE),
        claim(composed, QUOTE),
        files={"src/app.py": APP},
    )

    assert len(set(found[:5])) == 1 and found[0] is not None
    assert found[5] == found[6] and found[5] not in (None, found[0])


def test_another_fact_or_another_anchor_is_another_finding(indexing: Any) -> None:
    found = findings_of(
        indexing,
        claim(STATEMENT, QUOTE),
        claim(STATEMENT.upper(), QUOTE),
        claim(STATEMENT, "self.adapter.send(request)"),
        claim(STATEMENT, QUOTE, "self.adapter.close()"),
        claim(STATEMENT, "self.adapter.close()"),
        files={"src/app.py": APP},
    )

    assert None not in found and len(set(found)) == 5


def test_lines_added_above_change_neither_keys_nor_findings(indexing: Any) -> None:
    """If the text moves, the fact is the same."""
    claims = [claim(STATEMENT, QUOTE), claim("close() closes.", "self.adapter.close()")]
    corpus = indexing({"src/app.py": APP})
    observed, _ = corpus.observe("What?", START, [indexing.answer(*claims)])
    before = corpus.anchor(observed)

    corpus.checkout.write("src/app.py", '"""A module."""\n\nimport os\n\n\n' + APP)
    moved = indexing()
    observed, _ = moved.observe("What?", START, [indexing.answer(*claims)])
    after = moved.anchor(observed)

    assert [one.finding for one in after.claims] == [
        one.finding for one in before.claims
    ]
    assert [one.state for one in after.claims] == [ClaimState.ANCHORED] * 2
    anchors_before = [one.citations[0].anchor for one in before.claims]
    anchors_after = [one.citations[0].anchor for one in after.claims]
    assert [(one.unit, one.interval) for one in anchors_after] == [
        (one.unit, one.interval) for one in anchors_before
    ]
    assert [one.lines for one in anchors_before] == [(3, 3), (6, 6)]
    assert [one.lines for one in anchors_after] == [(8, 8), (11, 11)]


def test_anchors_of_a_finding_are_in_the_order_of_the_documents_and_of_their_text(
    indexing: Any,
) -> None:
    files = {"src/app.py": APP, "docs/a.md": "# Guide\n\nUse send.\n\nThen close.\n"}
    corpus = indexing(files)
    quotes = ["self.adapter.close()", "Then close.", QUOTE, "Use send.", "Then close."]
    observed, _ = corpus.observe(
        "What?",
        ["main:src/app.py", "main:docs/a.md"],
        [indexing.answer(claim(STATEMENT, *quotes))],
    )

    (found,) = corpus.anchor(observed).findings

    # The text cited twice the same way is one anchor.
    assert [anchor.quote for anchor in found.anchors] == [
        "Use send.",
        "Then close.",
        QUOTE,
        "self.adapter.close()",
    ]
