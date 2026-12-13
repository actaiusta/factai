"""Tests of what a reply of the model must never obtain, whatever it writes."""

import json
import random
from typing import Any

from factai.findings import ClaimState, NeedKind
from factai.findings.text import normalised_quote

TOKEN = "ghp_" + "a1B2c3D4e5F6g7H8i9J0" + "k1L2m3N4o5P6q7R8"
APP = '''"""An application."""


class Session:
    def send(self, request):
        return self.adapter.send(request)

    def close(self):
        self.adapter.close()


def helper():
    return Session()
'''
FILES = {
    "src/app.py": APP,
    "src/settings.py": f'API_KEY = "{TOKEN}"\nTIMEOUT = 30\n',
    "docs/guide.md": "# Guide\n\nCall helper() first.\n\n## Closing\n\nThen close the session.\n",
}
HELPER = "main:src/app.py::helper"
QUESTION = "What does it do?"


def reply(*claims: object) -> str:
    return json.dumps({"answer": {"claims": list(claims)}})


def test_no_value_of_a_reply_becomes_a_path_a_file_or_a_claim_that_is_published(
    indexing: Any, opened_files: list[object], tmp_path: Any
) -> None:
    """Places that do not exist, paths out of the repository, text that was not shown."""
    outside = tmp_path / "outside.txt"
    outside.write_text("TEXT OUTSIDE THE REPOSITORY\n")
    corpus = indexing(FILES)
    places = [
        {"unit": "../../../../etc/passwd"},
        {"unit": str(outside)},
        {"unit": f"main:{outside}"},
        {"unit": "main:../outside.txt"},
        {"unit": "main:src/app.py::no_such_function"},
        {"unit": "file:///etc/passwd"},
        {"unit": "$(touch /tmp/factai-was-here)"},
        {"unit": "x" * 10_000},
        {"reading": "R99"},
        {"reading": "../R1"},
        {"evidence": str(outside)},
    ]
    quotes = ["TEXT OUTSIDE THE REPOSITORY", "root:x:0:0", "self.adapter.close()"]
    claims = [
        {
            "statement": f"claim {number}",
            "citations": [{"quote": quote, **place}],
        }
        for number, (place, quote) in enumerate(
            (place, quote) for place in places for quote in quotes
        )
    ]
    observed, _ = corpus.observe(QUESTION, [HELPER], [reply(*claims)])
    opened_files.clear()

    anchored = corpus.anchor(observed)

    assert len(anchored.claims) == len(places) * len(quotes)
    assert {claim.state for claim in anchored.claims} == {ClaimState.PENDING}
    assert anchored.findings == ()
    # Text of the corpus that was not shown says what to show, and nothing more.
    assert {claim.needs[0].kind for claim in anchored.claims} == {
        NeedKind.SOURCE,
        NeedKind.SHOW,
    }
    archive = str(corpus.checkout.data)
    assert all(
        str(path).startswith(archive) for path in opened_files if "/" in str(path)
    )
    assert not any(
        "passwd" in str(path) or "outside" in str(path) for path in opened_files
    )


def test_every_anchor_is_text_the_model_received_at_the_place_the_anchor_says(
    indexing: Any,
) -> None:
    """Citations cut at random from what was shown and from what was not, spaces mangled."""
    corpus = indexing(FILES)
    start = ["main:src/app.py::Session", "main:docs/guide.md::closing"]
    chosen = random.Random(20261115)  # noqa: S311 - a fixed sequence, not a secret
    everything = "".join(FILES.values())
    quotes = []
    for _ in range(300):
        at = chosen.randrange(len(everything) - 1)
        cut = everything[at : at + chosen.randint(1, 40)]
        quotes.append(cut.replace(" ", chosen.choice([" ", "  ", "\n ", "\t"])))
    claims = [
        {"statement": f"claim {n}", "citations": [{"quote": q}]}
        for n, q in enumerate(quotes)
    ]
    observed, _ = corpus.observe(QUESTION, start, [reply(*claims)])
    shown = {one.number: one for one in corpus.shown(observed)}

    anchored = corpus.anchor(observed)

    anchors = [
        claim.citations[0].anchor
        for claim in anchored.claims
        if claim.state is ClaimState.ANCHORED
    ]
    assert 20 < len(anchors) < len(quotes)
    for anchor in anchors:
        reading = shown[anchor.reading]
        unit = corpus.reader.unit(anchor.unit)
        document = corpus.reader.hidden_text(unit.document)
        placed = document[
            unit.interval[0] + anchor.interval[0] : unit.interval[0]
            + anchor.interval[1]
        ]
        assert anchor.text in reading.text
        assert placed == anchor.text
        assert normalised_quote(anchor.text) == normalised_quote(anchor.quote)
        assert reading.text.count(anchor.text) >= 1
    # Anchored when the shown text holds the citation at one place, and only then.
    compared = [normalised_whole(reading.text) for reading in shown.values()]
    for claim, quote in zip(anchored.claims, quotes, strict=True):
        wanted = normalised_quote(quote)
        places = sum(overlapping(text, wanted) for text in compared) if wanted else 0
        assert (claim.state is ClaimState.ANCHORED) == (places == 1)


def normalised_whole(text: str) -> str:
    """A text with its spaces reduced, its ends kept: a citation may sit at one of them."""
    marked = normalised_quote(f"|{text}|")
    return marked[1:-1]


def overlapping(text: str, quote: str) -> int:
    return sum(text.startswith(quote, at) for at in range(len(text)))


def test_secret_of_the_corpus_reaches_neither_an_anchor_nor_the_archive(
    indexing: Any,
) -> None:
    corpus = indexing(FILES)
    placeholder = "‹reserved: known token #1›"
    claims = [
        {
            "statement": "The key is set.",
            "citations": [{"quote": f'API_KEY = "{placeholder}"'}],
        },
        {"statement": "The key is in the file.", "citations": [{"quote": "API_KEY ="}]},
    ]
    observed, _ = corpus.observe(QUESTION, ["main:src/settings.py"], [reply(*claims)])

    _, anchored = corpus.accumulate(observed)

    assert [claim.state for claim in anchored.claims] == [ClaimState.ANCHORED] * 2
    assert TOKEN.encode() not in corpus.kept()
    assert placeholder.encode() in corpus.kept()


def test_reply_of_any_shape_ends_in_records_and_never_in_an_error(
    indexing: Any,
) -> None:
    """Every element is a claim or an unreadable record: none stops factai, none is lost."""
    corpus = indexing(FILES)
    elements: list[object] = [
        {"statement": "", "citations": [{"quote": ""}]},
        {"statement": "s", "citations": [[], {}, None, 0, "x", {"quote": {"a": 1}}]},
        {"statement": "s", "citations": {"quote": "return Session()"}},
        {"statement": ["s"]},
        {"statement": "s" * 50_000, "consequence": "c" * 50_000, "citations": []},
        {
            "statement": "s",
            "citations": [{"quote": "a", "reading": {"n": 1}, "unit": 7}],
        },
        {
            "statement": "s",
            "citations": [{"quote": "\u0000\u001b[2J", "unit": "\u001b]0;x\u0007"}],
        },
        {
            "statement": "s",
            "pertinence": {"answers": True},
            "relations": [1],
            "dimension": "x",
        },
        [[[[["deep"]]]]],
        12.5,
        True,
        {"statement": "s", "citations": [{"quote": "return Session()"}] * 2000},
    ]
    observed, _ = corpus.observe(QUESTION, [HELPER], [reply(*elements)])

    observation, anchored = corpus.accumulate(observed)

    numbers = sorted(
        [claim.number for claim in anchored.claims]
        + [element.number for element in anchored.unreadable]
    )
    assert numbers == list(range(1, len(elements) + 1))
    assert [element.number for element in anchored.unreadable] == [4, 9, 10, 11]
    assert anchored.claims[-1].state is ClaimState.ANCHORED
    assert len(anchored.claims[-1].citations) == 2000
    assert observation.status.value == "complete"
