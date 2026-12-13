"""Tests of the names a person writes: read strictly, resolved only when one name answers."""

from typing import Any

import pytest

from factai import knowledge
from factai.knowledge import Ambiguous, Kind, Named, NotAName, Resolved, Unknown

FILES = {"src/app.py": "def connect():\n    return open_session()\n"}
START = ["main:src/app.py"]
FACT = {
    "statement": "connect opens a session.",
    "citations": [{"quote": "return open_session()"}],
}


@pytest.mark.parametrize(
    ("written", "name"),
    [
        ("O-3c1a", Named(Kind.OBSERVATION, "O-3c1a", None)),
        ("O-3C1A9F", Named(Kind.OBSERVATION, "O-3c1a9f", None)),
        ("A-f7df.3", Named(Kind.CLAIM, "A-f7df", 3)),
        ("F-abfe", Named(Kind.FINDING, "F-abfe", None)),
        ("F-abfe#2", Named(Kind.FINDING, "F-abfe", 2)),
    ],
)
def test_name_is_read_with_its_kind_and_its_number(written: str, name: Named) -> None:
    assert knowledge.named(written) == name


@pytest.mark.parametrize(
    "written",
    [
        "O-3c1",
        "O-3c1g",
        "o-3c1a",
        "X-3c1a",
        " O-3c1a",
        "O-3c1a ",
        "O-3c1a\n",
        # A claim is named with its number, an anchor only after a finding.
        "A-f7df",
        "O-3c1a.2",
        "F-abfe.2",
        "O-3c1a#2",
        "A-f7df.3#1",
        "F-abfe#0",
        "A-f7df.03",
        "F-abfe#" + "9" * 10,
        "O-" + "a" * 65,
        # What a pattern of SQL would read as any character.
        "O-3c1a%",
        "O-3c_a",
        "O-%",
    ],
)
def test_what_is_not_written_as_a_name_is_refused_before_the_archive_is_asked(
    written: str,
) -> None:
    with pytest.raises(NotAName) as refused:
        knowledge.named(written)

    assert str(refused.value) == ""


def make(indexing: Any, count: int) -> tuple[Any, list[str]]:
    """Make observations, each with one finding, and return their names."""
    corpus = indexing(FILES)
    names = []
    for number in range(count):
        claim = {**FACT, "statement": f"Fact {number}."}
        observed, _ = corpus.observe(
            f"Question {number}?", START, [indexing.answer(claim)]
        )
        observation, _ = corpus.accumulate(observed)
        names.append(observation.id)
    return corpus, names


def test_prefix_that_one_name_starts_with_resolves_to_it(indexing: Any) -> None:
    corpus, (name,) = make(indexing, 1)
    with corpus.archive.database.reading() as connection:
        (finding,) = connection.execute("SELECT id FROM findings").fetchone()
        (claim,) = connection.execute("SELECT id FROM claims").fetchone()
    other = "0" if name[2] != "0" else "1"

    def resolved(written: str) -> object:
        return knowledge.resolve(corpus.archive, knowledge.named(written))

    assert resolved(name[:6]) == Resolved(name)
    assert resolved("O-" + name[2:8].upper()) == Resolved(name)
    assert resolved(name) == Resolved(name)
    assert resolved(f"A-{name[2:6]}.1") == Resolved(claim)
    # The anchor is read with the finding; whether it has that many is asked later.
    assert resolved(f"F-{finding[2:6]}#3") == Resolved(finding, 3)
    assert resolved(f"A-{name[2:6]}.2") == Unknown()
    assert resolved(f"O-{other}{name[3:6]}") == Unknown()
    assert resolved(name + "0") == Unknown()


def test_prefix_that_several_names_start_with_lists_at_most_twenty_and_whether_more(
    indexing: Any,
) -> None:
    corpus, names = make(indexing, 30)
    with corpus.archive.database.reading() as connection:
        claims = sorted(row[0] for row in connection.execute("SELECT id FROM claims"))
        findings = sorted(
            row[0] for row in connection.execute("SELECT id FROM findings")
        )
    by_first = {}
    for name in names:
        by_first.setdefault(name[:3], []).append(name)
    common, sharing = max(by_first.items(), key=lambda item: len(item[1]))

    def resolved(kind: Kind, prefix: str, number: int | None = None) -> object:
        return knowledge.resolve(corpus.archive, Named(kind, prefix, number))

    assert resolved(Kind.OBSERVATION, "O-") == Ambiguous(
        tuple(sorted(names)[:20]), more=True
    )
    assert resolved(Kind.CLAIM, "A-", 1) == Ambiguous(
        tuple(claims[:20]), more=len(claims) > 20
    )
    assert resolved(Kind.FINDING, "F-") == Ambiguous(
        tuple(findings[:20]), more=len(findings) > 20
    )
    assert len(sharing) >= 2
    assert resolved(Kind.OBSERVATION, common) == Ambiguous(
        tuple(sorted(sharing)[:20]), more=len(sharing) > 20
    )
