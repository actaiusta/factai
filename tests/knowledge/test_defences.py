"""Tests of what the archive must never give back: text the current protection rules reserve."""

import json
from datetime import timedelta
from typing import Any

from factai import knowledge
from factai.findings import ClaimState

TOKEN = "ghp_" + "a1B2c3D4e5F6g7H8i9J0" + "k1L2m3N4o5P6q7R8"
PLACEHOLDER = "‹reserved: known token #1›"
FILES = {
    "src/settings.py": f'API_KEY = "{TOKEN}"\nTIMEOUT = 30\n',
    "src/app.py": "def connect():\n    return open_session()\n",
}
SETTINGS = "main:src/settings.py"
# What a model writes after it was sent the key: rules of an earlier version did not hide it.
REPLY = json.dumps(
    {
        "answer": {
            "claims": [
                {
                    "statement": f"The key is {TOKEN}.",
                    "consequence": f"Rotate {TOKEN}.",
                    "citations": [
                        {"quote": f'API_KEY = "{PLACEHOLDER}"'},
                        {"quote": "TIMEOUT = 30"},
                    ],
                },
                {"statement": "Written in clear.", "citations": [{"quote": TOKEN}]},
                {"note": TOKEN},
            ]
        }
    }
)


def everything_given_back(corpus: Any, observation: str) -> str:
    """Ask the archive every question the commands ask, and put the answers together."""
    standing = knowledge.standing_in(corpus.archive, corpus.state, corpus.reader)
    archive = corpus.archive
    known = knowledge.known_observation(archive, standing, observation)
    record = known.observation.record
    fingerprints = {one.fingerprint for one in record.readings} | {
        fingerprint
        for request in record.requests
        for fingerprint in (
            *(part.fingerprint for part in request.parts),
            request.response,
        )
        if fingerprint is not None
    }
    answers: list[object] = [
        known,
        knowledge.known_findings(archive, standing, corpus.reader),
        knowledge.claims_of(archive, standing, observation),
        knowledge.known_claim(archive, standing, f"A-{observation[2:]}.2"),
        knowledge.pending_claims(archive, standing, of_decayed=True),
        knowledge.unreadable(archive, standing, of_decayed=True),
        [
            knowledge.recorded_text(archive, standing, known.observation, fingerprint)
            for fingerprint in sorted(fingerprints)
        ],
    ]
    for finding in knowledge.known_findings(archive, standing, corpus.reader):
        answers.extend([finding, knowledge.consequences(finding)])
    return repr(answers)


def recorded_in_clear(corpus: Any) -> None:
    """Make the kept anchors and citations hold the key, as rules that did not hide it gave."""
    with corpus.archive.database.transaction() as connection:
        for table, column in (("findings", "anchors"), ("claims", "citations")):
            connection.execute(
                f"UPDATE {table} SET {column} = replace({column}, ?, ?)",  # noqa: S608
                (PLACEHOLDER, TOKEN),
            )


def hidden_by_earlier_rules(corpus: Any, observation: str) -> None:
    """Make the archive say the observation read the key with rules that did not hide it."""
    archive = corpus.archive
    with archive.database.reading() as connection:
        (current,) = connection.execute(
            "SELECT fingerprint FROM readings WHERE observation = ?", (observation,)
        ).fetchone()
    in_clear = archive.texts.read(current).replace(PLACEHOLDER, TOKEN)
    earlier = archive.texts.add(in_clear)
    with archive.database.transaction() as connection:
        connection.execute(
            "UPDATE readings SET fingerprint = ?, rules_fingerprint = 'earlier',"
            " document_fingerprint = 'earlier', map = '[]' WHERE observation = ?",
            (earlier, observation),
        )
        connection.execute(
            "UPDATE record_steps SET parts = replace(parts, ?, ?) WHERE observation = ?",
            (current, earlier, observation),
        )
        connection.execute("DELETE FROM validity")


def test_texts_of_an_observation_hidden_by_other_rules_that_no_longer_holds_never_come_out(
    indexing: Any,
) -> None:
    corpus = indexing(FILES)
    observed, _ = corpus.observe("What is the key?", [SETTINGS], [REPLY])
    observation, anchored = corpus.accumulate(observed)
    # A minute later: at the same moment the order would be that of the names.
    corpus.moment += timedelta(minutes=1)
    unread, _ = corpus.observe("And now?", [SETTINGS], [f"no {TOKEN}", f"not {TOKEN}"])
    whole, _ = corpus.accumulate(unread)
    recorded_in_clear(corpus)
    # While the observations were made with the current rules, their texts come out.
    standing = knowledge.standing_in(corpus.archive, corpus.state, corpus.reader)
    (finding,) = knowledge.known_findings(corpus.archive, standing, corpus.reader)
    assert TOKEN in repr(finding.anchors)
    assert TOKEN in everything_given_back(corpus, observation.id)
    assert TOKEN in everything_given_back(corpus, whole.id)
    assert [claim.state for claim in anchored.claims] == [
        ClaimState.ANCHORED,
        ClaimState.PENDING,
    ]

    hidden_by_earlier_rules(corpus, observation.id)
    hidden_by_earlier_rules(corpus, whole.id)

    given_back = everything_given_back(corpus, observation.id)
    assert TOKEN not in given_back
    assert TOKEN not in everything_given_back(corpus, whole.id)
    assert "Withheld" in given_back
    # What says where the text was still comes out.
    standing = knowledge.standing_in(corpus.archive, corpus.state, corpus.reader)
    (finding,) = knowledge.known_findings(corpus.archive, standing, corpus.reader)
    assert finding.units == (f"{SETTINGS}::API_KEY", f"{SETTINGS}::TIMEOUT")
    assert isinstance(finding.statement, knowledge.Withheld)
    assert knowledge.exposures(corpus.archive, corpus.state, corpus.reader) == (
        observation.id,
        whole.id,
    )


def test_text_of_another_observation_is_not_given_back_as_one_of_its_texts(
    indexing: Any,
) -> None:
    """The decision on what comes out is taken per observation: a text is asked for with it."""
    corpus = indexing(FILES)
    first, _ = corpus.observe("What is the key?", [SETTINGS], [REPLY])
    first_observation, _ = corpus.accumulate(first)
    second, _ = corpus.observe(
        "What does connect do?", ["main:src/app.py"], [indexing.answer()]
    )
    second_observation, _ = corpus.accumulate(second)
    hidden_by_earlier_rules(corpus, first_observation.id)
    standing = knowledge.standing_in(corpus.archive, corpus.state, corpus.reader)
    response = first_observation.record.requests[0].response

    try:
        knowledge.recorded_text(corpus.archive, standing, second_observation, response)
    except knowledge.NotOfTheRecord as refused:
        assert TOKEN not in repr(refused) and response not in str(refused)
    else:
        raise AssertionError("a text of another observation was given back")
