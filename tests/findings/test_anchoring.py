"""Tests of the anchoring: when a citation is found at one place of the text the model received."""

import json
from typing import Any

import pytest

from factai.findings import (
    Anchor,
    ClaimState,
    Detail,
    HintState,
    Need,
    NeedKind,
    Note,
)
from factai.findings.shown import Shown, ShownReading

TOKEN = "ghp_" + "a1B2c3D4e5F6g7H8i9J0" + "k1L2m3N4o5P6q7R8"
APP = '''"""An application."""


class Session:
    """Keeps a connection."""

    def send(self, request):
        return self.adapter.send(request)

    def close(self):
        self.adapter.close()


def helper():
    return Session()
'''
SETTINGS = f'API_KEY = "{TOKEN}"\nTIMEOUT = 30\n'
FILES = {
    "src/app.py": APP,
    "src/settings.py": SETTINGS,
    "src/other.py": "def send(message):\n    return message\n",
    "uv.lock": "name = locked-package\n",
}
SESSION = "main:src/app.py::Session"
SEND = "main:src/app.py::Session.send"
CLOSE = "main:src/app.py::Session.close"
HELPER = "main:src/app.py::helper"
QUESTION = "What does it do?"
PRECISE = NeedKind.PRECISE_QUOTE


def reply(*citations: object, statement: str = "A fact.") -> str:
    claim = {"statement": statement, "citations": list(citations)}
    return json.dumps({"answer": {"claims": [claim]}})


def anchored_with(indexing: Any, start: list[str], text: str, **options: Any) -> Any:
    """Read the starting points, give the reply, and return what the one claim became."""
    corpus = indexing(FILES)
    observed, _ = corpus.observe(QUESTION, start, [text], **options)
    (claim,) = corpus.anchor(observed).claims
    return claim


def test_citation_found_once_is_anchored_to_the_innermost_unit_that_holds_it(
    indexing: Any,
) -> None:
    quote = "def send(self,   request):\n return self.adapter.send(request)"

    claim = anchored_with(indexing, [SESSION], reply({"quote": quote}))

    (cited,) = claim.citations
    corpus = indexing()
    send = corpus.reader.unit(SEND)
    reading = corpus.reader.text(corpus.reader.unit(SESSION))
    assert claim.state is ClaimState.ANCHORED and claim.needs == ()
    assert cited.hint is HintState.ABSENT
    assert cited.anchor == Anchor(
        state=corpus.state.id,
        unit=SEND,
        # The whole text of the method: counted from where the method starts.
        interval=(0, send.interval[1] - send.interval[0]),
        lines=(7, 8),
        quote=quote,
        text="def send(self, request):\n        return self.adapter.send(request)",
        reading=1,
        reading_fingerprint=reading.fingerprint,
        notes=(),
    )


@pytest.mark.parametrize(
    "quote",
    [
        "Self.adapter.close()",
        "self.adapter.close ()",
        "self.adapter.close();",
        "selfadapter.close()",
        "self.adapter.closе()",
    ],
)
def test_citation_that_differs_by_more_than_spaces_is_not_anchored(
    indexing: Any, quote: str
) -> None:
    claim = anchored_with(indexing, [SESSION], reply({"quote": quote}))

    assert claim.state is ClaimState.PENDING
    assert claim.needs == (Need(NeedKind.SOURCE, Detail.TEXT_NOT_FOUND),)


@pytest.mark.parametrize(
    ("named", "hint", "unit", "notes"),
    [
        # Found at two places: the place the citation names says which.
        ({"unit": "Session.close"}, HintState.VALID, CLOSE, ()),
        ({"unit": CLOSE}, HintState.VALID, CLOSE, ()),
        ({"unit": "app.py::Session.send"}, HintState.VALID, SEND, ()),
    ],
)
def test_place_a_citation_names_chooses_among_the_places_its_text_is_found_at(
    indexing: Any, named: dict[str, str], hint: HintState, unit: str, notes: Any
) -> None:
    claim = anchored_with(
        indexing, [SESSION], reply({"quote": "self.adapter", **named})
    )

    (cited,) = claim.citations
    assert (cited.hint, cited.anchor.unit, cited.anchor.notes) == (hint, unit, notes)


@pytest.mark.parametrize(
    ("named", "hint", "count"),
    [
        ({}, HintState.ABSENT, 2),
        # The whole reading holds both places; so does the class.
        ({"reading": "R1"}, HintState.VALID, 2),
        ({"unit": "Session"}, HintState.VALID, 2),
        # A place that does not exist, or that two units answer to, narrows nothing.
        ({"reading": "R7"}, HintState.INVALID, 2),
        ({"unit": "Session.open"}, HintState.INVALID, 2),
        ({"unit": "send"}, HintState.INVALID, 2),
        # A place that exists and does not hold the text narrows nothing either.
        ({"unit": "helper"}, HintState.VALID, 2),
        ({"unit": "other.py"}, HintState.VALID, 2),
    ],
)
def test_citation_found_at_several_places_needs_to_be_more_precise(
    indexing: Any, named: dict[str, str], hint: HintState, count: int
) -> None:
    claim = anchored_with(
        indexing, [SESSION], reply({"quote": "self.adapter", **named})
    )

    (cited,) = claim.citations
    assert (cited.hint, cited.anchor) == (hint, None)
    assert claim.needs == (Need(PRECISE, Detail.POSITIONS, count),)


def test_citation_found_once_but_not_where_it_says_is_anchored_with_a_note(
    indexing: Any,
) -> None:
    quote = "return Session()"
    text = reply(
        {"quote": quote, "reading": "R1"},
        {"quote": quote, "unit": "Session.send"},
        {"quote": quote, "reading": "R2"},
        {"quote": quote, "reading": "R9"},
    )

    claim = anchored_with(indexing, [SESSION, HELPER], text)

    assert [
        (cited.hint, cited.anchor.reading, cited.anchor.notes)
        for cited in claim.citations
    ] == [
        (HintState.VALID, 2, (Note.HINT_DIFFERS,)),
        (HintState.VALID, 2, (Note.HINT_DIFFERS,)),
        (HintState.VALID, 2, ()),
        (HintState.INVALID, 2, ()),
    ]
    assert {cited.anchor.unit for cited in claim.citations} == {HELPER}


def test_overlapping_occurrences_are_as_many_places() -> None:
    """Counted once, a repeated text would pass for a single place."""
    reading = ShownReading(1, "main:a.txt", "a.txt", 10, 0, 1, "f" * 64, "x aaa y")

    places = Shown([reading]).places("aa")

    assert [(place.start, place.end) for place in places] == [(12, 14), (13, 15)]


def test_text_in_the_corpus_that_was_not_shown_is_never_an_anchor(
    indexing: Any,
) -> None:
    """Found in a file the model did not receive, it says what to show, and proves nothing."""
    corpus = indexing(FILES)
    close = corpus.reader.unit(CLOSE)
    observed, _ = corpus.observe(
        QUESTION, [HELPER], [reply({"quote": "self.adapter.close()"})]
    )
    spent = observed.record.steps[0].size

    (claim,) = corpus.anchor(observed).claims

    (need,) = claim.needs
    assert claim.state is ClaimState.PENDING and claim.finding is None
    assert claim.citations[0].anchor is None
    assert need == Need(
        NeedKind.SHOW,
        unit=CLOSE,
        fingerprint=close.fingerprint,
        size=need.size,
        fits=True,
    )
    # As one more reading: its lines between those that open and close it.
    assert need.size == -(
        -len(
            f"=== R2 · {CLOSE} · full · fp {close.fingerprint[:12]} · lines 10-11 ===\n"
            "def close(self):\n        self.adapter.close()\n"
            f"=== END R2 · fp {close.fingerprint[:32]} ==="
        )
        // 4
    )
    assert observed.identity.budget.reading - spent > need.size


@pytest.mark.parametrize(
    ("short_of_it", "fits"), [(None, False), (1, False), (0, True)]
)
def test_text_to_show_says_whether_the_observation_had_room_left_for_it(
    indexing: Any, short_of_it: int | None, fits: bool
) -> None:
    """Room for `helper` alone, or for the text to show but one token, or for both."""
    corpus = indexing(FILES)
    planned = corpus.plan(QUESTION, [HELPER])
    first, _ = corpus.observe(
        QUESTION, [HELPER], [reply({"quote": "self.adapter.close()"})]
    )
    size = corpus.anchor(first).claims[0].needs[0].size
    room = 0 if short_of_it is None else size - short_of_it
    reading = planned.total + room
    context = planned.identity.budget.instructions + 6000 + -(-reading * 1000 // 600)
    observed, _ = corpus.observe(
        QUESTION,
        [HELPER],
        [reply({"quote": "self.adapter.close()"})],
        settings=indexing.model(context),
    )

    (claim,) = corpus.anchor(observed).claims

    assert observed.identity.budget.reading == reading
    assert (claim.needs[0].kind, claim.needs[0].fits) == (NeedKind.SHOW, fits)


@pytest.mark.parametrize(
    ("citation", "need"),
    [
        # In two units of the corpus: none is the one to show.
        ({"quote": "self.adapter"}, Need(PRECISE, Detail.CANDIDATES, 2)),
        ({"quote": "send("}, Need(PRECISE, Detail.CANDIDATES, 2)),
        # Nowhere in what factai reads: a lockfile is not read, a secret is hidden.
        ({"quote": "locked-package"}, Need(NeedKind.SOURCE, Detail.TEXT_NOT_FOUND)),
        ({"quote": TOKEN}, Need(NeedKind.SOURCE, Detail.TEXT_NOT_FOUND)),
        ({"quote": "no such text"}, Need(NeedKind.SOURCE, Detail.TEXT_NOT_FOUND)),
        ({"quote": " \n\t"}, Need(PRECISE, Detail.EMPTY_QUOTE)),
        ({"quote": ""}, Need(PRECISE, Detail.EMPTY_QUOTE)),
    ],
)
def test_citation_that_is_not_in_the_shown_text_has_the_need_that_says_what_it_lacks(
    indexing: Any, citation: dict[str, str], need: Need
) -> None:
    claim = anchored_with(indexing, [HELPER], reply(citation))

    assert (claim.state, claim.needs) == (ClaimState.PENDING, (need,))


def test_unit_a_citation_names_is_the_one_to_show_among_those_that_hold_its_text(
    indexing: Any,
) -> None:
    named = {"quote": "self.adapter", "unit": "Session.close"}

    claim = anchored_with(indexing, [HELPER], reply(named))

    (need,) = claim.needs
    assert (need.kind, need.unit, claim.citations[0].hint) == (
        NeedKind.SHOW,
        CLOSE,
        HintState.VALID,
    )


def test_citation_with_a_placeholder_is_anchored_and_says_the_model_did_not_see_the_text(
    indexing: Any,
) -> None:
    placeholder = "‹reserved: known token #1›"
    text = reply(
        {"quote": f'API_KEY = "{placeholder}"'},
        {"quote": "known token #1"},
        {"quote": "TIMEOUT = 30"},
    )

    claim = anchored_with(indexing, ["main:src/settings.py"], text)

    assert claim.state is ClaimState.ANCHORED
    assert [(cited.anchor.text, cited.anchor.notes) for cited in claim.citations] == [
        (f'API_KEY = "{placeholder}"', (Note.RESERVED_TEXT,)),
        ("known token #1", (Note.RESERVED_TEXT,)),
        ("TIMEOUT = 30", ()),
    ]


def test_claim_is_anchored_only_if_every_one_of_its_citations_is(indexing: Any) -> None:
    """With the wrong citation taken away, the claim would no longer be what the model sustained."""
    text = reply({"quote": "return Session()"}, {"quote": "no such text"}, 7)

    claim = anchored_with(indexing, [HELPER], text)

    assert (claim.state, claim.finding) == (ClaimState.PENDING, None)
    # The citation that is anchored stays recorded with its anchor.
    assert [cited.anchor is not None for cited in claim.citations] == [
        True,
        False,
        False,
    ]
    assert claim.needs == (
        Need(NeedKind.SOURCE, Detail.TEXT_NOT_FOUND),
        Need(NeedKind.SOURCE, Detail.MALFORMED_CITATION),
    )


def test_claim_without_citations_is_kept_as_a_hypothesis(indexing: Any) -> None:
    claim = anchored_with(indexing, [HELPER], reply())

    assert (claim.state, claim.citations) == (ClaimState.PENDING, ())
    assert claim.needs == (Need(NeedKind.SOURCE, Detail.NO_CITATIONS),)


CUT = (
    "# Notes\n\n-----BEGIN PRIVATE KEY-----\n"
    "MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQC7VJTUt9Us8cKj\n"
    "## Inside\n"
    "MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQC7VJTUt9Us8cKj\n"
    "## Later\n"
    "MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQC7VJTUt9Us8cKj\n"
    "-----END PRIVATE KEY-----\nAfter the key.\n\nMore text.\n"
)
LATER = "main:notes.md::notes.\u2026~2"
KEY = "\u2039reserved: private key #1\u203a"


@pytest.mark.parametrize(
    ("start", "line_of_key"),
    [
        ("main:notes.md", 3),
        # The section shows the key on its own first line, where it is cut.
        (LATER, 7),
    ],
)
def test_interval_of_an_anchor_is_counted_in_the_text_of_its_unit(
    indexing: Any, start: str, line_of_key: int
) -> None:
    """The section starts inside the key: it has four line ends fewer than the document."""
    corpus = indexing({"notes.md": CUT})
    later = corpus.reader.unit(LATER)
    text = reply({"quote": "After the key."}, {"quote": "More text."}, {"quote": KEY})
    observed, _ = corpus.observe(QUESTION, [start], [text])

    (claim,) = corpus.anchor(observed).claims

    own = corpus.reader.text(later)
    assert own.dropped_after_first == 4
    assert [
        (
            cited.anchor.unit,
            own.text[cited.anchor.interval[0] : cited.anchor.interval[1]],
            cited.anchor.lines,
        )
        for cited in claim.citations
    ] == [
        (LATER, "After the key.", (10, 10)),
        (LATER, "More text.", (12, 12)),
        (LATER, KEY, (line_of_key, line_of_key)),
    ]
    # In the document the same text is further on, by the line ends the section lacks.
    document = corpus.reader.hidden_text("notes.md")
    first = claim.citations[0].anchor.interval[0] + later.interval[0] + 4
    assert document[first : first + len("After the key.")] == "After the key."


def test_unit_all_of_whose_text_is_reserved_is_neither_an_anchor_nor_a_candidate(
    indexing: Any,
) -> None:
    """The model saw a placeholder of the unit around it, never a text of its own."""
    ending = CUT[: CUT.index("After the key.") - 1]
    corpus = indexing({"notes.md": ending, "other.md": "# Other\n\nNothing.\n"})
    hidden = [unit for unit in corpus.reader.units("notes.md") if not unit.has_text]
    shown, _ = corpus.observe(QUESTION, ["main:notes.md"], [reply({"quote": KEY})])
    not_shown, _ = corpus.observe(QUESTION, ["main:other.md"], [reply({"quote": KEY})])

    (anchored,) = corpus.anchor(shown).claims
    (sought,) = corpus.anchor(not_shown).claims

    assert len(hidden) == 2
    assert anchored.citations[0].anchor.unit == "main:notes.md::notes"
    assert sought.needs == (
        Need(
            NeedKind.SHOW,
            unit="main:notes.md::notes",
            fingerprint=corpus.reader.unit("main:notes.md::notes").fingerprint,
            size=sought.needs[0].size,
            fits=True,
        ),
    )
