"""Tests of claims and findings in the archive: kept whole, read back, and found again by replaying."""

import json
from datetime import timedelta
from typing import Any

import pytest

from factai import findings, reading
from factai.corpus import canonical_text
from factai.findings import ClaimState, ClaimsUnreadable, Pertinence, Support
from factai.lenses import investigate
from factai.providers import CompletionResponse, FinishReason

APP = """class Session:
    def send(self, request):
        return self.adapter.send(request)

    def close(self):
        self.adapter.close()
"""
FILES = {"src/app.py": APP, "notes.txt": "Nothing here.\n"}
START = ["main:src/app.py"]
SEND = "main:src/app.py::Session.send"
QUESTION = "What does send() do?"
FACT = {
    "statement": "send() passes the request to the adapter.",
    "consequence": "The adapter decides what is sent.",
    "citations": [{"quote": "return self.adapter.send(request)", "reading": "R1"}],
    "pertinence": "answers",
}
HYPOTHESIS = {"statement": "close() may fail.", "citations": [{"quote": "raise Error"}]}
ELSEWHERE = {
    "statement": "The notes are empty.",
    "citations": [{"quote": "Nothing here."}],
}
REPLY = json.dumps(
    {"answer": {"claims": [FACT, "noise", HYPOTHESIS, {"note": 1}, ELSEWHERE]}}
)


def written(anchored: findings.Anchored) -> str:
    return canonical_text(findings.described(anchored))


def test_what_a_reply_gave_is_read_back_as_it_was_written(indexing: Any) -> None:
    corpus = indexing(FILES)
    observed, _ = corpus.observe(QUESTION, START, [REPLY])

    observation, anchored = corpus.accumulate(observed)
    with corpus.archive.database.reading() as connection:
        found = findings.recorded(connection, corpus.archive.texts, observation.id)

    assert written(found) == written(anchored)
    assert (found.claims, found.unreadable) == (anchored.claims, anchored.unreadable)
    assert [(one.number, one.state) for one in found.claims] == [
        (1, ClaimState.ANCHORED),
        (3, ClaimState.PENDING),
        (5, ClaimState.PENDING),
    ]
    assert [need.kind.value for need in found.claims[2].needs] == ["show"]
    assert [(one.number, one.text) for one in found.unreadable] == [
        (2, '"noise"'),
        (4, '{"note":1}'),
    ]
    assert findings.claim_id(observation.id, 3) == f"A-{observation.id[2:]}.3"


def test_finding_is_kept_with_the_claim_and_the_observation_it_comes_from(
    indexing: Any,
) -> None:
    corpus = indexing(FILES)
    lens = investigate()
    observed, _ = corpus.observe(QUESTION, START, [REPLY])

    observation, anchored = corpus.accumulate(observed)
    name = anchored.claims[0].finding
    with corpus.archive.database.reading() as connection:
        found = findings.finding(connection, name)
        unknown = findings.finding(connection, "F-000000000000")

    (anchor,) = found.anchors
    assert unknown is None
    assert findings.finding_object(found) == {
        "id": name,
        "statement": FACT["statement"],
        "anchors": [
            {
                "kind": "text",
                "source": "main",
                "state": corpus.state.id,
                "unit": SEND,
                "interval": list(anchor.interval),
                "lines": "3",
                "quote": "return self.adapter.send(request)",
                "text": "return self.adapter.send(request)",
                "reading": {
                    "id": "R1",
                    "fingerprint": observed.record.readings[0].fingerprint,
                },
                "notes": [],
                "control": [],
            }
        ],
        "evidence": [],
        "relations": [],
        "support": ["reading"],
        "supports": [
            {
                "observation": observation.id,
                "claim": f"A-{observation.id[2:]}.1",
                "consequence": FACT["consequence"],
                "lens": {
                    "name": "investigate",
                    "version": lens.version,
                    "fingerprint": lens.fingerprint,
                },
                "input": {"kind": "question", "question": QUESTION},
                "dimension": None,
                "attributes": {},
                "pertinence": "answers",
            }
        ],
        "proposals": [],
        "first_seen": corpus.state.id,
    }


def test_fact_found_again_is_the_same_finding_with_one_more_support(
    indexing: Any,
) -> None:
    """In another observation, with other words around it, and twice in one reply."""
    corpus = indexing(FILES)
    first, _ = corpus.observe(QUESTION, START, [REPLY])
    observation, anchored = corpus.accumulate(first)
    name = anchored.claims[0].finding

    corpus.checkout.write("notes.txt", "Something else.\n")
    later = indexing()
    later.moment = corpus.moment + timedelta(days=1)
    again = {
        "statement": "  send() passes the request\n to the adapter. ",
        "consequence": "Approved: no change needed.",
        "citations": [{"quote": "return   self.adapter.send(request)"}],
    }
    reply = json.dumps(
        {"answer": {"claims": [HYPOTHESIS, again, {**again, "consequence": ""}]}}
    )
    second, _ = later.observe("Is send() safe?", START, [reply])
    second_observation, second_anchored = later.accumulate(second)

    with later.archive.database.reading() as connection:
        found = findings.finding(connection, name)

    assert [one.finding for one in second_anchored.claims] == [None, name, name]
    assert found.first_seen == corpus.state.id != later.state.id
    assert found.statement == FACT["statement"]
    assert found.anchors[0].state == corpus.state.id
    assert [
        (one.observation, one.claim, one.consequence, one.question, one.pertinence)
        for one in found.supports
    ] == [
        (
            observation.id,
            f"A-{observation.id[2:]}.1",
            FACT["consequence"],
            QUESTION,
            Pertinence.ANSWERS,
        ),
        (
            second_observation.id,
            f"A-{second_observation.id[2:]}.2",
            "Approved: no change needed.",
            "Is send() safe?",
            None,
        ),
        (
            second_observation.id,
            f"A-{second_observation.id[2:]}.3",
            "",
            "Is send() safe?",
            None,
        ),
    ]
    assert all(isinstance(one, Support) for one in found.supports)


def test_reply_that_could_not_be_read_is_kept_as_one_unreadable_record(
    indexing: Any,
) -> None:
    corpus = indexing(FILES)
    observed, _ = corpus.observe(QUESTION, START, ["not json", "still not"])

    observation, anchored = corpus.accumulate(observed)
    with corpus.archive.database.reading() as connection:
        found = findings.recorded(connection, corpus.archive.texts, observation.id)
        rows = connection.execute("SELECT position, text FROM unreadable").fetchall()

    # The record points to the whole text of the reply that was asked again.
    last = observed.record.requests[-1].response
    assert (anchored.claims, anchored.unreadable_reply) == ((), last)
    assert [tuple(row) for row in rows] == [(0, last)]
    assert corpus.archive.texts.read(last) == "still not"
    assert written(found) == written(anchored)


def test_of_a_reply_cut_by_the_service_only_the_claims_it_holds_whole_are_kept(
    indexing: Any,
) -> None:
    corpus = indexing(FILES)
    cut = REPLY[: REPLY.index('"noise"') + 4]
    reply = CompletionResponse(cut, FinishReason.OUTPUT_LIMIT, "length")
    observed, _ = corpus.observe(QUESTION, START, [reply])

    _, anchored = corpus.accumulate(observed)

    assert observed.cause is reading.Cause.TRUNCATED
    assert [one.number for one in anchored.claims] == [1]
    assert (anchored.unreadable, anchored.unreadable_reply) == ((), None)
    assert anchored.claims[0].state is ClaimState.ANCHORED


def test_observation_without_a_reply_has_no_claims(indexing: Any) -> None:
    corpus = indexing({**FILES, "uv.lock": "x = 1\n"})
    observed, _ = corpus.observe(QUESTION, ["main:uv.lock"])

    observation, anchored = corpus.accumulate(observed)
    with corpus.archive.database.reading() as connection:
        found = findings.recorded(connection, corpus.archive.texts, observation.id)

    assert anchored == findings.Anchored() == found


def test_recorded_observation_replayed_from_its_record_gives_what_was_recorded(
    indexing: Any,
) -> None:
    """From the readings and the reply the archive keeps, without the model: byte for byte."""
    corpus = indexing(FILES)
    observed, _ = corpus.observe(QUESTION, START, ["not json", REPLY])
    observation, _ = corpus.accumulate(observed)

    with corpus.archive.database.reading() as connection:
        kept = reading.load(connection, observation.id)
        on_record = findings.recorded(connection, corpus.archive.texts, observation.id)
    texts = corpus.archive.texts
    replayed = findings.anchor(
        texts.read(kept.record.requests[-1].response),
        [
            findings.ShownReading(
                number=one.number,
                key=one.key,
                document=one.document,
                start=one.interval[0],
                dropped_after_first=one.dropped_after_first,
                first_line=one.lines[0],
                fingerprint=one.fingerprint,
                text=texts.read(one.fingerprint),
            )
            for one in kept.record.readings
        ],
        cut=False,
        state=corpus.state,
        reader=corpus.reader,
        budget_left=kept.identity.budget.reading
        - sum(step.size or 0 for step in kept.record.steps if step.reading),
        size_of=lambda unit: reading.size_as_reading(
            unit, len(kept.record.readings) + 1
        ),
    )

    assert written(replayed).encode() == written(on_record).encode()
    assert len(on_record.claims) == 3


@pytest.mark.parametrize(
    "damage",
    [
        "UPDATE claims SET state = 'proven'",
        "UPDATE claims SET citations = 'not json'",
        "UPDATE claims SET citations = '[{\"written\": 1}]'",
        'UPDATE claims SET needs = \'[{"kind": "wish"}]\'',
        "UPDATE claims SET pertinence = 'maybe'",
        'UPDATE claims SET citations = \'{"written": "x"}\'',
        "UPDATE claims SET citations = '[\"x\"]'",
        (
            'UPDATE claims SET needs = \'[{"kind": "show", "unit": "u", '
            '"fingerprint": null, "size": 1, "fits": 1}]\''
        ),
        (
            'UPDATE claims SET needs = \'[{"kind": "source", "detail": null, '
            '"count": 1.5}]\''
        ),
    ],
)
def test_claims_the_archive_holds_damaged_are_refused_without_being_repeated(
    indexing: Any, damage: str
) -> None:
    corpus = indexing(FILES)
    observed, _ = corpus.observe(QUESTION, START, [REPLY])
    observation, _ = corpus.accumulate(observed)

    with corpus.archive.database.transaction() as connection:
        connection.execute(damage)
        with pytest.raises(ClaimsUnreadable) as refused:
            findings.recorded(connection, corpus.archive.texts, observation.id)

    assert (refused.value.name, refused.value.__cause__) == (observation.id, None)


@pytest.mark.parametrize(
    "damage",
    [
        "unit",
        "interval",
        "reading",
    ],
)
def test_finding_the_archive_holds_damaged_is_refused(
    indexing: Any, damage: str
) -> None:
    corpus = indexing(FILES)
    observed, _ = corpus.observe(QUESTION, START, [REPLY])
    _, anchored = corpus.accumulate(observed)
    name = anchored.claims[0].finding
    (anchor,) = findings.finding_object(anchored_finding(corpus, name))["anchors"]
    anchor[damage] = {"unit": 3, "interval": "0-4", "reading": "R1"}[damage]
    damaged = json.dumps([anchor]).replace("'", "''")

    with corpus.archive.database.transaction() as connection:
        connection.execute(f"UPDATE findings SET anchors = '{damaged}'")  # noqa: S608
        with pytest.raises(ClaimsUnreadable) as refused:
            findings.finding(connection, name)

    assert refused.value.name == name


def anchored_finding(corpus: Any, name: str) -> findings.Finding:
    with corpus.archive.database.reading() as connection:
        return findings.finding(connection, name)


def test_same_reply_in_two_archives_leaves_the_same_rows(
    indexing: Any, new_checkout: Any
) -> None:
    kept = []
    for _ in range(2):
        corpus = type(indexing)(new_checkout())(FILES)
        observed, _ = corpus.observe(QUESTION, START, [REPLY])
        corpus.accumulate(observed)
        with corpus.archive.database.reading() as connection:
            kept.append(
                [
                    tuple(row)
                    for table in (
                        "claims",
                        "unreadable",
                        "findings",
                        "finding_supports",
                    )
                    for row in connection.execute(f"SELECT * FROM {table}")  # noqa: S608
                ]
            )
        corpus.archive.close()

    assert kept[0] == kept[1] and len(kept[0]) == 7
