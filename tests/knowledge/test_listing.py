"""Tests of what the archive gives back: claims waiting, unreadable elements, kept texts."""

import json
from datetime import timedelta
from typing import Any

import pytest

from factai import knowledge
from factai.findings import ClaimState, NeedKind
from factai.reading import Validity

APP = "def send(request):\n    return adapter.send(request)\n"
FILES = {"src/app.py": APP, "docs/notes.md": "# Notes\n\nKeep it short.\n"}
SEND = "main:src/app.py::send"
NOTES = "main:docs/notes.md"
FACT = {
    "statement": "send passes it on.",
    "citations": [{"quote": "return adapter.send(request)"}],
}
WAITING = {"statement": "Notes are short.", "citations": [{"quote": "Keep it short."}]}


def two_observations(indexing: Any) -> tuple[Any, str, str]:
    """One reads send(), one the notes; each leaves a claim waiting and an unreadable element."""
    corpus = indexing(FILES)
    made = []
    for minutes, start in enumerate([SEND, NOTES]):
        corpus.moment = indexing.moment + timedelta(minutes=minutes)
        reply = json.dumps(
            {"answer": {"claims": [FACT, WAITING if start == SEND else "x", "y"]}}
        )
        observed, _ = corpus.observe(f"Q{minutes}?", [start], [reply])
        observation, _ = corpus.accumulate(observed)
        made.append(observation.id)
    return corpus, made[0], made[1]


def test_claims_waiting_are_those_of_observations_that_hold_unless_all_are_asked(
    indexing: Any,
) -> None:
    corpus, on_send, on_notes = two_observations(indexing)
    corpus.checkout.write("docs/notes.md", "# Notes\n\nKeep it shorter.\n")
    corpus.checkout.commit()
    changed = indexing()
    standing = changed.standing()

    held = knowledge.pending_claims(changed.archive, standing, of_decayed=False)
    every = knowledge.pending_claims(changed.archive, standing, of_decayed=True)

    assert not standing.holds(on_notes) and standing.holds(on_send)
    # Each waits to be shown what the other observation read.
    assert [(claim.id, claim.units) for claim in held] == [
        (f"A-{on_send[2:]}.2", (f"{NOTES}::notes",))
    ]
    assert [(claim.observation, claim.number) for claim in every] == [
        (on_send, 2),
        (on_notes, 1),
    ]
    assert [(claim.needs[0].kind, claim.units) for claim in every] == [
        (NeedKind.SHOW, (f"{NOTES}::notes",)),
        (NeedKind.SHOW, (SEND,)),
    ]
    assert every[1].validity == standing.validity[on_notes]
    assert {claim.state for claim in every} == {ClaimState.PENDING}


def test_unreadable_elements_are_those_of_observations_that_hold_unless_all_are_asked(
    indexing: Any,
) -> None:
    corpus, on_send, on_notes = two_observations(indexing)
    # A minute later: at the same moment the order would be that of the names.
    corpus.moment = indexing.moment + timedelta(minutes=2)
    observed, _ = corpus.observe("Q2?", [SEND], ["not json", "still not json"])
    whole, _ = corpus.accumulate(observed)
    corpus.checkout.write("docs/notes.md", "# Notes\n\nKeep it shorter.\n")
    corpus.checkout.commit()
    changed = indexing()
    standing = changed.standing()

    held = knowledge.unreadable(changed.archive, standing, of_decayed=False)
    every = knowledge.unreadable(changed.archive, standing, of_decayed=True)

    assert [(one.observation, one.number, one.text) for one in held] == [
        (on_send, 3, '"y"'),
        # A reply none of which could be read: the whole reply, at place 0.
        (whole.id, 0, "still not json"),
    ]
    assert [(one.observation, one.number) for one in every] == [
        (on_send, 3),
        (on_notes, 2),
        (on_notes, 3),
        (whole.id, 0),
    ]


def test_claim_and_observation_are_found_by_their_whole_names_only(
    indexing: Any,
) -> None:
    corpus, on_send, _ = two_observations(indexing)
    standing = corpus.standing()

    claim = knowledge.known_claim(corpus.archive, standing, f"A-{on_send[2:]}.1")
    observation = knowledge.known_observation(corpus.archive, standing, on_send)

    assert (claim.statement, claim.state, claim.finding is not None) == (
        FACT["statement"],
        ClaimState.ANCHORED,
        True,
    )
    assert claim.units == (SEND,)
    assert (observation.observation.id, observation.validity, observation.shown) == (
        on_send,
        Validity(),
        True,
    )
    assert knowledge.known_claim(corpus.archive, standing, f"A-{on_send[2:]}.9") is None
    assert (
        knowledge.known_claim(corpus.archive, standing, f"A-{on_send[2:8]}.1") is None
    )
    assert knowledge.known_observation(corpus.archive, standing, on_send[:8]) is None
    assert (
        knowledge.known_finding(
            corpus.archive, standing, corpus.reader, "F-000000000000"
        )
        is None
    )


def test_kept_texts_of_an_observation_are_given_back_by_their_fingerprints(
    indexing: Any,
) -> None:
    corpus, on_send, _ = two_observations(indexing)
    standing = corpus.standing()
    known = knowledge.known_observation(corpus.archive, standing, on_send)
    record = known.observation.record

    read = knowledge.recorded_text(
        corpus.archive, standing, known.observation, record.readings[0].fingerprint
    )
    reply = knowledge.recorded_text(
        corpus.archive, standing, known.observation, record.requests[0].response
    )

    assert read == "def send(request):\n    return adapter.send(request)"
    assert json.loads(reply)["answer"]["claims"][0] == FACT
    with pytest.raises(knowledge.NotOfTheRecord):
        knowledge.recorded_text(corpus.archive, standing, known.observation, "0" * 64)


@pytest.mark.parametrize(
    ("holds", "rules", "shown"),
    [
        (True, {"current"}, True),
        (True, {"earlier"}, True),
        (False, {"current"}, True),
        (False, set(), True),
        (False, {"earlier"}, False),
        (False, {"current", "earlier"}, False),
    ],
)
def test_texts_come_out_when_the_observation_holds_or_only_current_rules_hid_what_it_read(
    holds: bool, rules: set[str], shown: bool
) -> None:
    from factai.reading import Decay, Decayed

    validity = Validity() if holds else Validity((Decayed(1, "k", (Decay.CHANGED,)),))

    assert knowledge.may_show(validity, rules, "current") is shown


def test_finding_gives_the_unit_of_each_anchor_in_their_order(indexing: Any) -> None:
    """Two anchors in one unit: an anchor is named by its number, held back or not."""
    corpus = indexing(FILES)
    claim = {
        "statement": "send passes the request on.",
        "citations": [
            {"quote": "def send(request):"},
            {"quote": "return adapter.send(request)"},
        ],
    }
    observed, _ = corpus.observe(
        "Q?", [SEND], [json.dumps({"answer": {"claims": [claim]}})]
    )
    corpus.accumulate(observed)

    standing = knowledge.standing_in(corpus.archive, corpus.state, corpus.reader)
    (finding,) = knowledge.known_findings(corpus.archive, standing, corpus.reader)

    assert finding.units == (SEND, SEND)
