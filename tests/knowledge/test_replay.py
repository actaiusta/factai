"""Tests of the replay: what a recorded reply gives, worked out again from the archive alone."""

import json
from typing import Any

import pytest

from factai import knowledge
from factai.providers import CompletionResponse, ErrorKind, FinishReason, ProviderError

APP = """class Session:
    def send(self, request):
        return self.adapter.send(request)

    def close(self):
        self.adapter.close()
"""
FILES = {
    "src/app.py": APP,
    "notes.txt": "Nothing here.\n",
    "docs/guide.md": "# Guide\n\nCall send first.\n\n## Closing\n\nThen close.\n",
    "uv.lock": "name = locked\n",
}
START = ["main:src/app.py::Session.send"]
CLAIMS = [
    {
        "statement": "send() passes the request on.",
        "consequence": "Nothing to change.",
        "citations": [{"quote": "return self.adapter.send(request)", "reading": "R1"}],
        "pertinence": "answers",
    },
    "not a claim",
    # Found only in the corpus: one unit, then two.
    {"statement": "close() closes.", "citations": [{"quote": "self.adapter.close()"}]},
    {"statement": "Two places.", "citations": [{"quote": "close"}]},
    {"statement": "Nowhere.", "citations": [{"quote": "raise Error"}, 7]},
    {
        "statement": "The guide says so.",
        "citations": [{"quote": "Then close.", "unit": "closing"}],
    },
]
REPLY = json.dumps({"answer": {"claims": CLAIMS}})
WHOLE = REPLY[: REPLY.index('"Two places."')]


def replies(indexing: Any, shape: str) -> tuple[list[str], list[object]]:
    """The starting points and the replies of an observation of each shape."""
    planned = indexing.plan("What?", START) if shape == "prompt cut" else None
    estimate = (
        planned.identity.budget.instructions + planned.total
        if planned is not None
        else 0
    )
    return {
        "complete": (START, [REPLY]),
        "cut": (
            START,
            [CompletionResponse(WHOLE, FinishReason.OUTPUT_LIMIT, "length")],
        ),
        "corrected": (START, [json.dumps({"claims": CLAIMS}), REPLY]),
        "unreadable": (START, ["not json", "still not json"]),
        "correction failed": (START, ["not json", ProviderError(ErrorKind.TRANSIENT)]),
        "prompt cut": (
            START,
            [
                CompletionResponse(
                    REPLY, FinishReason.STOP, "stop", (estimate - 1) // 2, 9
                )
            ],
        ),
        "nothing to read": (["main:uv.lock"], []),
    }[shape]


SHAPES = [
    "complete",
    "cut",
    "corrected",
    "unreadable",
    "correction failed",
    "prompt cut",
    "nothing to read",
]


@pytest.mark.parametrize("shape", SHAPES)
def test_observation_of_every_shape_replays_as_it_was_recorded(
    indexing: Any, shape: str
) -> None:
    corpus = indexing(FILES)
    start, given = replies(corpus, shape)
    observed, _ = corpus.observe("What?", start, given)
    observation, _ = corpus.accumulate(observed)

    replayed = knowledge.replay(corpus.archive, observation.id)
    again = knowledge.replay(corpus.archive, observation.id)

    assert isinstance(replayed, knowledge.Replayed)
    assert replayed == again
    assert replayed.differing == ()
    assert replayed.texts_shown


def test_replay_of_the_complete_shape_works_out_every_kind_of_claim(
    indexing: Any,
) -> None:
    """So that the replay above compares something: anchored, shown, imprecise, missing."""
    corpus = indexing(FILES)
    observed, _ = corpus.observe("What?", START, [REPLY])

    _, anchored = corpus.accumulate(observed)

    assert [claim.state.value for claim in anchored.claims] == ["anchored"] + [
        "pending"
    ] * 4
    assert [claim.needs[0].kind.value for claim in anchored.claims[1:]] == [
        "show",
        "precise_quote",
        "source",
        "show",
    ]
    assert [one.number for one in anchored.unreadable] == [2]


CUT = (
    "# Notes\n\n-----BEGIN PRIVATE KEY-----\n"
    "MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQC7VJTUt9Us8cKj\n"
    "## Later\n"
    "MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQC7VJTUt9Us8cKj\n"
    "-----END PRIVATE KEY-----\nAfter the key.\n\nMore text.\n"
)


def test_reading_that_starts_inside_reserved_text_replays_as_it_was_recorded(
    indexing: Any,
) -> None:
    corpus = indexing({"notes.md": CUT})
    claim = {"statement": "s", "citations": [{"quote": "More text."}]}
    observed, _ = corpus.observe(
        "What?", ["main:notes.md::\u2026"], [indexing.answer(claim)]
    )
    observation, anchored = corpus.accumulate(observed)

    assert anchored.claims[0].state.value == "anchored"
    replayed = knowledge.replay(corpus.archive, observation.id)
    assert isinstance(replayed, knowledge.Replayed)
    assert replayed.differing == ()


def test_observation_of_a_state_that_is_no_longer_current_replays_from_the_archive(
    indexing: Any,
) -> None:
    """The files of that moment are gone: the citations sought in the corpus find them still."""
    corpus = indexing(FILES)
    observed, _ = corpus.observe("What?", START, [REPLY])
    observation, _ = corpus.accumulate(observed)

    corpus.checkout.write("src/app.py", "def other():\n    pass\n")
    corpus.checkout.write("docs/guide.md", "# Guide\n\nRewritten.\n")
    corpus.checkout.commit()
    now = indexing()

    assert now.state.id != corpus.state.id
    replayed = knowledge.replay(now.archive, observation.id)
    assert isinstance(replayed, knowledge.Replayed)
    assert replayed.differing == ()


def read_again_differently(corpus: Any) -> None:
    """Make the archive record the state as a later version reads it: one document not readable."""
    with corpus.archive.database.transaction() as connection:
        connection.execute(
            "INSERT INTO doc_obscured SELECT bytes_fingerprint, path, producer, 'later',"
            " format, format_reason, 0, NULL, NULL, NULL FROM doc_obscured"
            " WHERE path = CAST('notes.txt' AS BLOB)"
        )
        connection.execute(
            "UPDATE state_documents SET readable = 0, obscured_fingerprint = NULL"
            " WHERE path = CAST('notes.txt' AS BLOB)"
        )


def test_state_read_again_differently_is_said_and_not_replayed(indexing: Any) -> None:
    """With other units and other candidates, a difference would be the reading's, not the anchoring's."""
    corpus = indexing(FILES)
    observed, _ = corpus.observe("What?", START, [REPLY])
    observation, _ = corpus.accumulate(observed)

    read_again_differently(corpus)
    replayed = knowledge.replay(corpus.archive, observation.id)

    assert isinstance(replayed, knowledge.ReadDifferently)
    assert replayed.recorded == observation.state_structure != replayed.now


def test_claim_that_is_not_what_the_reply_gives_is_a_difference(indexing: Any) -> None:
    corpus = indexing(FILES)
    observed, _ = corpus.observe("What?", START, [REPLY])
    observation, _ = corpus.accumulate(observed)
    with corpus.archive.database.transaction() as connection:
        connection.execute(
            "UPDATE claims SET state = 'anchored', needs = '[]' WHERE number = 3"
        )
        connection.execute("UPDATE unreadable SET position = 9 WHERE position = 2")

    replayed = knowledge.replay(corpus.archive, observation.id)

    assert isinstance(replayed, knowledge.Replayed)
    assert replayed.differing == (2, 3, 9)
    assert replayed.recorded[3]["state"] == "anchored"
    assert replayed.replayed[3]["state"] == "pending"
    assert (2 in replayed.recorded, 2 in replayed.replayed) == (False, True)


def test_reply_none_of_which_could_be_read_is_compared_too(indexing: Any) -> None:
    corpus = indexing(FILES)
    observed, _ = corpus.observe("What?", START, ["not json", "still not json"])
    observation, _ = corpus.accumulate(observed)
    other = corpus.archive.texts.add("another reply")
    with corpus.archive.database.transaction() as connection:
        connection.execute(
            "UPDATE unreadable SET text = ? WHERE position = 0", (other,)
        )

    replayed = knowledge.replay(corpus.archive, observation.id)

    assert isinstance(replayed, knowledge.Replayed)
    assert replayed.differing == (0,)
    assert replayed.recorded[0] == {"unreadable_reply": other}


def test_replay_of_an_observation_hidden_by_other_rules_says_its_texts_may_not_come_out(
    indexing: Any,
) -> None:
    """Whether it holds is not known without the current state: only the places may come out."""
    corpus = indexing(FILES)
    observed, _ = corpus.observe("What?", START, [REPLY])
    observation, _ = corpus.accumulate(observed)
    with corpus.archive.database.transaction() as connection:
        connection.execute("UPDATE claims SET statement = 'Changed.' WHERE number = 1")
        connection.execute("UPDATE readings SET rules_fingerprint = 'earlier'")

    replayed = knowledge.replay(corpus.archive, observation.id)

    assert isinstance(replayed, knowledge.Replayed)
    assert replayed.differing == (1,)
    assert not replayed.texts_shown


def test_observation_the_archive_does_not_hold_is_not_replayed(indexing: Any) -> None:
    corpus = indexing(FILES)

    assert knowledge.replay(corpus.archive, "O-000000000000") is None
