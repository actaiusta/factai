"""Tests of the exposures: text the current rules reserve, sent with rules that did not."""

from datetime import timedelta
from typing import Any

import pytest

from factai import knowledge

TOKEN = "ghp_" + "a1B2c3D4e5F6g7H8i9J0" + "k1L2m3N4o5P6q7R8"
FILES = {
    "src/settings.py": f'API_KEY = "{TOKEN}"\nTIMEOUT = 30\n',
    "src/app.py": "def connect():\n    return open_session()\n",
}
SETTINGS = "main:src/settings.py"


@pytest.mark.parametrize(
    ("hidden", "reserved", "exposed"),
    [
        # Hidden as now, or by a wider stretch, or by two that meet: nothing was sent.
        ([(10, 50)], [(10, 50)], False),
        ([(0, 80)], [(10, 50)], False),
        ([(10, 30), (30, 50)], [(10, 50)], False),
        ([(30, 50), (5, 30)], [(10, 50)], False),
        # Half of it, or none of it, was hidden: the rest was sent.
        ([(10, 40)], [(10, 50)], True),
        ([(10, 30), (31, 50)], [(10, 50)], True),
        ([], [(10, 50)], True),
        ([(60, 90)], [(10, 50)], True),
        # Nothing is reserved now.
        ([(10, 50)], [], False),
        ([], [(10, 10)], False),
    ],
)
def test_stretch_reserved_now_is_exposed_unless_all_of_it_was_hidden(
    hidden: list[tuple[int, int]], reserved: list[tuple[int, int]], exposed: bool
) -> None:
    assert knowledge.exposes(hidden, reserved) is exposed


def sent_with_rules(corpus: Any, observation: str, hidden: str) -> None:
    """Make the archive say the observation hid the file with other rules, as a map says."""
    with corpus.archive.database.transaction() as connection:
        connection.execute(
            "UPDATE readings SET rules_fingerprint = 'earlier', map = ?"
            " WHERE observation = ?",
            (hidden, observation),
        )


def test_observation_that_sent_text_reserved_now_is_counted_once(indexing: Any) -> None:
    corpus = indexing(FILES)
    start = FILES["src/settings.py"].index(TOKEN)
    end = start + len(TOKEN)
    cases = {
        # The earlier rules hid the token, or a wider stretch around it.
        "same": f'[[{start}, {end}, "x"]]',
        "wider": f'[[0, {end + 5}, "x"]]',
        # They hid half of it, or nothing.
        "half": f'[[{start}, {start + 10}, "x"]]',
        "nothing": "[]",
    }
    made = {}
    # Made in this order, a minute apart, so as not to be listed by name.
    for minutes, (name, hidden) in enumerate(reversed(cases.items())):
        corpus.moment = indexing.moment + timedelta(minutes=minutes)
        observed, _ = corpus.observe(f"Case {name}?", [SETTINGS], [indexing.answer()])
        observation, _ = corpus.accumulate(observed)
        sent_with_rules(corpus, observation.id, hidden)
        made[name] = observation.id
    current, _ = corpus.observe("Now?", [SETTINGS], [indexing.answer()])
    corpus.accumulate(current)

    exposed = knowledge.exposures(corpus.archive, corpus.state, corpus.reader)

    assert exposed == (made["nothing"], made["half"])


def test_document_with_other_bytes_now_is_not_compared(indexing: Any) -> None:
    """What is reserved in another text says nothing of what was sent."""
    corpus = indexing(FILES)
    observed, _ = corpus.observe("Key?", [SETTINGS], [indexing.answer()])
    observation, _ = corpus.accumulate(observed)
    sent_with_rules(corpus, observation.id, "[]")

    corpus.checkout.write("src/settings.py", f'API_KEY = "{TOKEN}"\nTIMEOUT = 31\n')
    changed = indexing()

    assert knowledge.exposures(changed.archive, changed.state, changed.reader) == ()
    assert knowledge.exposures(corpus.archive, corpus.state, corpus.reader) == (
        observation.id,
    )


def test_reading_whose_key_is_gone_is_compared_with_the_whole_document(
    indexing: Any,
) -> None:
    """Where the unit was cannot be said: every stretch of the file counts."""
    corpus = indexing(FILES)
    observed, _ = corpus.observe("Key?", [SETTINGS], [indexing.answer()])
    observation, _ = corpus.accumulate(observed)
    with corpus.archive.database.transaction() as connection:
        connection.execute(
            "UPDATE readings SET key = 'main:src/settings.py::GONE',"
            " rules_fingerprint = 'earlier', map = '[]' WHERE observation = ?",
            (observation.id,),
        )

    assert knowledge.exposures(corpus.archive, corpus.state, corpus.reader) == (
        observation.id,
    )
