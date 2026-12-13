"""Tests of the validity: an observation holds while every unit it read is the same."""

import os
from dataclasses import replace
from typing import Any

import pytest

from factai.corpus import Document, Exclusion, Position, Unit
from factai.packs import Kind
from factai.reading import Decay, Decayed, Validity, validity_in
from factai.reading.validity import decay
from factai.store.tables import states as state_tables
from factai.store.tables import validity as validity_tables
from factai.store.tables.observations import StoredReading
from factai.store.tables.validity import StoredValidity

APP = """def send(request):
    return request


def close(adapter):
    adapter.close()
"""
FILES = {"src/app.py": APP, "notes.txt": "Notes.\n", "other.txt": "Other.\n"}
SEND = "main:src/app.py::send"
START = [SEND, "main:notes.txt"]
QUESTION = "What does send() do?"

READING = StoredReading(
    number=1,
    key=SEND,
    document="src/app.py",
    bytes_fingerprint="b" * 64,
    document_fingerprint="d" * 64,
    producer="python/1 python3.13",
    rules_fingerprint="r" * 64,
    starts=0,
    ends=36,
    dropped=0,
    first_line=1,
    last_line=2,
    fingerprint="f" * 64,
    map="[]",
)
DOCUMENT = Document(
    path="src/app.py",
    bytes_fingerprint="b" * 64,
    status=None,
    exclusion=None,
    format="python",
    format_reason=None,
    readable=True,
    obscured_fingerprint="0" * 64,
    producer="python/1 python3.13",
    rules_fingerprint="r" * 64,
)
UNIT = Unit(
    key=SEND,
    position=Position.INNER,
    kind=Kind.CALLABLE,
    subtype="function",
    container="main:src/app.py",
    document="src/app.py",
    interval=(0, 36),
    lines=(1, 2),
    fingerprint="f" * 64,
    producer="python/1 python3.13",
    has_text=True,
    characters=36,
    ends_with_line_end=False,
)
OTHER_TEXT = replace(UNIT, fingerprint="9" * 64)
OTHER_BYTES = replace(DOCUMENT, bytes_fingerprint="c" * 64)
OTHER_PRODUCER = replace(DOCUMENT, producer="python/2 python3.14")
OTHER_RULES = replace(DOCUMENT, rules_fingerprint="s" * 64)
BOTH = replace(OTHER_PRODUCER, rules_fingerprint="s" * 64)


@pytest.mark.parametrize(
    ("document", "unit", "reasons"),
    [
        (DOCUMENT, UNIT, ()),
        # The file changed elsewhere: the unit that was read has the same text.
        (OTHER_BYTES, UNIT, ()),
        (OTHER_BYTES, OTHER_TEXT, (Decay.CHANGED,)),
        (OTHER_BYTES, None, (Decay.MISSING,)),
        (None, None, (Decay.MISSING,)),
        (replace(DOCUMENT, exclusion=Exclusion.TOO_LARGE), UNIT, (Decay.MISSING,)),
        (replace(DOCUMENT, readable=False), UNIT, (Decay.MISSING,)),
        # The same bytes: what changed is factai, its rules, or both, not the text.
        (OTHER_PRODUCER, OTHER_TEXT, (Decay.FACTAI_UPGRADE,)),
        (OTHER_PRODUCER, None, (Decay.FACTAI_UPGRADE,)),
        (OTHER_RULES, OTHER_TEXT, (Decay.PROTECTION_CHANGED,)),
        (OTHER_RULES, None, (Decay.PROTECTION_CHANGED,)),
        (BOTH, OTHER_TEXT, (Decay.FACTAI_UPGRADE, Decay.PROTECTION_CHANGED)),
        # Another producer or other rules that leave the unit as it was change nothing.
        (BOTH, UNIT, ()),
        # Other bytes: the text changed, whatever else did.
        (replace(BOTH, bytes_fingerprint="c" * 64), OTHER_TEXT, (Decay.CHANGED,)),
    ],
)
def test_reading_decays_for_what_made_its_unit_another_text(
    document: Document | None, unit: Unit | None, reasons: tuple[Decay, ...]
) -> None:
    assert decay(READING, document, unit) == reasons


def recorded(indexing: Any) -> tuple[Any, str]:
    corpus = indexing(FILES)
    observed, _ = corpus.observe(QUESTION, START, [indexing.answer()])
    return corpus, corpus.record(observed).id


def validity_after(indexing: Any, observation: str) -> Validity:
    """Index the repository as it is now and say whether the observation holds there."""
    now = indexing()
    return validity_in(now.archive, now.state, now.reader, [observation])[observation]


def test_observation_holds_while_what_it_read_is_the_same_text(indexing: Any) -> None:
    corpus, observation = recorded(indexing)
    in_its_state = validity_after(indexing, observation)

    # Changes that touch nothing it read: another file, another function of the file.
    corpus.checkout.write("other.txt", "Changed.\n")
    corpus.checkout.write("src/app.py", APP.replace("adapter.close()", "pass"))
    elsewhere = validity_after(indexing, observation)

    assert (in_its_state, elsewhere) == (Validity(), Validity())
    assert elsewhere.valid


def test_observation_decays_with_the_reason_of_each_reading_that_changed(
    indexing: Any,
) -> None:
    corpus, observation = recorded(indexing)

    corpus.checkout.write("src/app.py", APP.replace("return request", "return None"))
    changed = validity_after(indexing, observation)
    os.remove(corpus.checkout.root / "notes.txt")
    changed_and_missing = validity_after(indexing, observation)
    corpus.checkout.write("src/app.py", APP.replace("def send", "def post"))
    renamed = validity_after(indexing, observation)

    assert changed == Validity((Decayed(2, SEND, (Decay.CHANGED,)),))
    assert not changed.valid
    assert changed_and_missing == Validity(
        (
            Decayed(1, "main:notes.txt", (Decay.MISSING,)),
            Decayed(2, SEND, (Decay.CHANGED,)),
        )
    )
    assert renamed.decayed[1] == Decayed(2, SEND, (Decay.MISSING,))


def test_validity_in_a_state_is_worked_out_once_and_kept(indexing: Any) -> None:
    corpus, observation = recorded(indexing)
    corpus.checkout.write("src/app.py", APP.replace("return request", "return None"))
    later = indexing()
    worked_out = validity_in(later.archive, later.state, later.reader, [observation])

    # What is kept is what is given back: a row written by hand shows it.
    planted = StoredValidity(observation, later.state.id, True, "[]")
    with later.archive.database.transaction() as connection:
        kept = validity_tables.read_validity(connection, observation, later.state.id)
        validity_tables.write_validity(connection, planted)
    given_back = validity_in(later.archive, later.state, later.reader, [observation])
    in_the_first_state = validity_in(
        corpus.archive, corpus.state, corpus.reader, [observation]
    )

    assert worked_out[observation] == Validity((Decayed(2, SEND, (Decay.CHANGED,)),))
    assert kept == StoredValidity(
        observation, later.state.id, False, f'[[2,"{SEND}",["changed"]]]'
    )
    assert given_back[observation] == Validity()
    assert in_the_first_state[observation] == Validity()


def test_validity_kept_for_a_state_does_not_outlive_another_reading_of_that_state(
    indexing: Any,
) -> None:
    """The same commit read with other rules keeps its name: what was kept must go."""
    corpus, observation = recorded(indexing)
    state = corpus.state.id
    stale = StoredValidity(observation, state, False, f'[[2,"{SEND}",["changed"]]]')
    with corpus.archive.database.transaction() as connection:
        validity_tables.write_validity(connection, stale)
        described = state_tables.read_state(connection, state)
        files = state_tables.read_state_files(connection, state)
    assert described is not None
    before = validity_in(corpus.archive, corpus.state, corpus.reader, [observation])

    with corpus.archive.database.transaction() as connection:
        # As the indexing does when it finds the state recorded as it was read before.
        state_tables.write_state(connection, described, files)
    after = validity_in(corpus.archive, corpus.state, corpus.reader, [observation])

    assert not before[observation].valid
    assert after[observation] == Validity()
