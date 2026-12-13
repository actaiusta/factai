"""Tests of the search in the corpus and of the innermost unit that holds a stretch."""

import random
from typing import Any

import pytest

from factai.corpus import Position, Unit
from factai.findings.search import _holders, candidates
from factai.findings.text import Normalised
from factai.findings.units import UnitsOfDocument
from factai.packs import Kind


def unit(name: str | None, start: int, end: int, container: str | None) -> Unit:
    key = "main:a.txt" if name is None else f"main:a.txt::{name}"
    return Unit(
        key=key,
        position=Position.ROOT if name is None else Position.INNER,
        kind=Kind.TEXT,
        subtype="document",
        container=container,
        document="a.txt",
        interval=(start, end),
        lines=(1, 1),
        fingerprint="f" * 64,
        producer="text/1",
        has_text=True,
        characters=end - start,
        ends_with_line_end=False,
    )


ROOT = "main:a.txt"
UNITS = [
    unit(None, 0, 100, None),
    unit("a", 10, 60, ROOT),
    unit("a.x", 10, 30, f"{ROOT}::a"),
    unit("a.y", 30, 60, f"{ROOT}::a"),
    unit("a.y.deep", 40, 50, f"{ROOT}::a.y"),
    unit("b", 60, 100, ROOT),
    unit("b.same", 60, 100, f"{ROOT}::b"),
]


@pytest.mark.parametrize(
    ("start", "end", "name"),
    [
        (0, 5, None),
        (10, 30, "a.x"),
        (12, 14, "a.x"),
        # A stretch that crosses from one unit into the next is in what holds both.
        (25, 35, "a"),
        (5, 15, None),
        (55, 65, None),
        (40, 50, "a.y.deep"),
        (39, 50, "a.y"),
        (45, 51, "a.y"),
        # Two units with the same stretch: the one inside the other.
        (60, 100, "b.same"),
        (99, 100, "b.same"),
        (0, 100, None),
    ],
)
def test_innermost_unit_is_the_smallest_whose_text_holds_the_whole_stretch(
    start: int, end: int, name: str | None
) -> None:
    found = UnitsOfDocument(UNITS).innermost(start, end)

    assert found is not None
    assert found.key == (ROOT if name is None else f"{ROOT}::{name}")


def nested_units(chosen: random.Random, length: int) -> list[Unit]:
    """Units nested at random in a text of a given length, in the order of the text."""
    units = [unit(None, 0, length, None)]

    def fill(container: Unit, start: int, end: int, depth: int) -> None:
        at = start
        while depth < 4 and end - at > 4:
            first = chosen.randint(at, end - 2)
            last = chosen.randint(first + 1, end)
            inner = unit(f"u{len(units)}", first, last, container.key)
            units.append(inner)
            fill(inner, first, last, depth + 1)
            at = last
            if chosen.random() < 0.3:
                break

    fill(units[0], 0, length, 0)
    return units


@pytest.mark.parametrize("seed", range(12))
def test_passing_over_repeated_occurrences_loses_no_unit(seed: int) -> None:
    """The quick way, edge by edge, names the units the slow way names, occurrence by occurrence."""
    chosen = random.Random(seed)  # noqa: S311 - a fixed sequence, not a secret
    text = "".join(chosen.choice("aab \n") for _ in range(300))
    compared = Normalised(text)
    units = UnitsOfDocument(nested_units(chosen, len(text)))

    for quote in ("a", "aa", "a a", "ab", "b a", "aaa", "a b a"):
        slow = {
            units.innermost(start, end).key
            for start, end in compared.occurrences(quote)
        }
        assert set(_holders(quote, compared, units)) == slow


def test_text_repeated_a_million_times_in_one_unit_is_looked_at_once() -> None:
    """A reply may cite one letter: the cost must not be that of every occurrence."""
    text = "a" * 1_000_000
    compared = Normalised(text)
    units = UnitsOfDocument([unit(None, 0, len(text), None)])
    looked: list[int] = []

    class Counting(str):
        __slots__ = ()

        def find(self, *arguments: Any) -> int:
            looked.append(1)
            return super().find(*arguments)

    compared.text = Counting(compared.text)

    assert _holders("a", compared, units) == [ROOT]
    assert len(looked) <= 3


def test_only_documents_that_are_read_are_searched(indexing: Any) -> None:
    corpus = indexing(
        {
            "a.py": "def one():\n    return shared_name\n",
            "b.md": "# Title\n\nThe shared_name is used.\n\n## Part\n\nMore shared_name.\n",
            "uv.lock": "shared_name = 1\n",
            "web/app.min.js": "var shared_name=1;\n",
        }
    )

    found = candidates(
        ["shared_name", "return shared_name", "nowhere at all", "used. ## Part"],
        corpus.state,
        corpus.reader,
    )

    assert found == {
        "shared_name": ("main:a.py::one", "main:b.md::title", "main:b.md::part"),
        "return shared_name": ("main:a.py::one",),
        "nowhere at all": (),
        # A text that crosses from a section into the next is held by the document.
        "used. ## Part": ("main:b.md::title",),
    }
    assert candidates([], corpus.state, corpus.reader) == {}
