"""Tests of the identity of an observation and of the identifier derived from it."""

import hashlib
import json
from dataclasses import replace
from typing import Any

import pytest

from factai.config import Provider
from factai.findings import contract
from factai.lenses import investigate, read_lens
from factai.reading.identity import (
    IdentityUnreadable,
    observation_id,
    read_identity,
    written_temperature,
)

FILES = {"src/app.py": "def send(request):\n    return request\n", "notes.txt": "N.\n"}
QUESTION = "What does send() do?"
START = ["main:src/app.py::send"]


def canonical(value: object) -> bytes:
    """The one way an object of texts and whole numbers is written."""
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode()


def test_identity_is_the_object_other_versions_and_tools_will_read(
    indexing: Any,
) -> None:
    corpus = indexing(FILES)
    lens = investigate()

    planned = corpus.plan(QUESTION, START, settings=indexing.model(12288, 2000))

    budget = planned.identity.budget
    described = {
        "state": corpus.state.id,
        "lens": {
            "name": "investigate",
            "version": lens.version,
            "fingerprint": lens.fingerprint,
            "contract": 1,
        },
        "input": {
            "kind": "question",
            "question": QUESTION,
            "from": START,
            "scope": {"purpose": "any", "origin": "any", "lifecycle": "any"},
            "dimensions": [],
            "asked_by": "user",
        },
        "policy": {
            "name": "direct",
            "reading_turns": 0,
            "requests_per_turn": 0,
            "verification_turns": 0,
        },
        "budget": {
            "reading": budget.reading,
            "context": 12288,
            "instructions": budget.instructions,
            "output_reserve": 2000,
            "quota_permille": 600,
        },
        "model": {
            "provider": "local",
            "name": "test-model",
            "temperature": "0",
            "max_output_tokens": 2000,
        },
        "language": "en",
    }
    first = "O-" + hashlib.sha256(canonical(described)).hexdigest()[:12]
    again = "O-" + hashlib.sha256(canonical({**described, "run": 2})).hexdigest()[:12]
    assert planned.identity.described() == described
    assert planned.identity.written().encode() == canonical(described)
    assert (
        observation_id(planned.identity, 1),
        observation_id(planned.identity, 2),
    ) == (first, again)


def test_same_question_on_the_same_text_to_the_same_model_has_one_identity(
    indexing: Any,
) -> None:
    corpus = indexing(FILES)
    other_lens = read_lens(
        b"---\nformat: 1\nname: investigate\nversion: 0.1.0\n"
        b"description: Another text.\ninput: question\n---\nLook closer.\n"
    )
    model = indexing.model

    same = [
        corpus.plan(QUESTION, START),
        corpus.plan("  What does\n\tsend()  do? \n", START * 2),
    ]
    others = [
        corpus.plan("What does send() return?", START),
        corpus.plan(QUESTION, [*START, "main:notes.txt"]),
        corpus.plan(QUESTION, START, lens=other_lens),
        corpus.plan(QUESTION, START, settings=model(context_tokens=16384)),
        corpus.plan(QUESTION, START, settings=model(max_output_tokens=5999)),
        corpus.plan(QUESTION, START, settings=model(temperature=0.2)),
        corpus.plan(QUESTION, START, settings=replace(model(), name="other-model")),
        corpus.plan(
            QUESTION, START, settings=model(provider=Provider.OPENAI, temperature=0.0)
        ),
    ]
    corpus.checkout.write("notes.txt", "Changed.\n")
    elsewhere = indexing().plan(QUESTION, START)

    fingerprints = [one.identity.fingerprint for one in (*same, *others, elsewhere)]
    assert fingerprints[0] == fingerprints[1]
    assert len(set(fingerprints)) == 1 + len(others) + 1


def test_provider_that_takes_no_temperature_has_none_in_the_identity_and_is_sent_none(
    indexing: Any,
) -> None:
    """The identity says what was asked of the provider, not how its service samples."""
    corpus = indexing(FILES)
    settings = indexing.model(provider=Provider.ANTHROPIC, temperature=None)

    observed, provider = corpus.observe(
        QUESTION, START, [indexing.answer()], settings=settings
    )

    (sent,) = provider.requests
    (request,) = observed.record.requests
    assert observed.identity.described()["model"] == {
        "provider": "anthropic",
        "name": "test-model",
        "temperature": None,
        "max_output_tokens": 6000,
    }
    assert (sent.temperature, request.temperature) == (None, None)


@pytest.mark.parametrize(
    ("temperature", "written"),
    [
        (0.0, "0"),
        (0.2, "0.2"),
        (1.0, "1"),
        (0.25, "0.25"),
        (1.50, "1.5"),
        (10.0, "10"),
        (1e-7, "0.0000001"),
        (1e22, "10000000000000000000000"),
        (None, None),
    ],
)
def test_temperature_is_written_as_a_decimal_text_without_needless_zeros(
    temperature: float | None, written: str | None
) -> None:
    assert written_temperature(temperature) == written


def test_identity_is_read_back_from_the_way_it_is_written(indexing: Any) -> None:
    corpus = indexing(FILES)
    identity = corpus.plan(QUESTION, START).identity

    assert read_identity(identity.written()) == identity
    assert contract.VERSION == identity.lens.contract


@pytest.mark.parametrize(
    "change",
    [
        lambda described: described["policy"].update(reading_turns=2),
        lambda described: described["input"].update(asked_by="lens"),
        lambda described: described.update(note="more"),
        lambda described: described.pop("language"),
        lambda described: described["budget"].update(reading="many"),
        lambda described: described["lens"].update(name=7),
        lambda described: described["model"].update(temperature=0),
    ],
)
def test_identity_that_says_what_this_version_does_not_read_is_refused(
    indexing: Any, change: Any
) -> None:
    """Read as if it were its own, it would be shown and reused as another question."""
    corpus = indexing(FILES)
    described = corpus.plan(QUESTION, START).identity.described()
    change(described)

    with pytest.raises(IdentityUnreadable):
        read_identity(canonical(described).decode())


def test_text_that_is_not_an_identity_is_refused_without_being_repeated() -> None:
    with pytest.raises(IdentityUnreadable) as refused:
        read_identity('{"input": {"question": "secret question"')

    assert "secret question" not in f"{refused.value!s}{refused.value!r}"
    assert refused.value.__cause__ is None
