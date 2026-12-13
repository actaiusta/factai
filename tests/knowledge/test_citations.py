"""Whether what a decayed finding cites is still in its place in a state."""

import dataclasses
from typing import Any

import pytest

from factai.corpus import NothingToShow, ShownText
from factai.knowledge.citations import cited_in_place

TOKEN = "ghp_" + "a1B2c3D4e5F6g7H8i9J0" + "k1L2m3N4o5P6q7R8"
APP = (
    "def run():\n"
    '    """Run the job."""\n'
    "    return job()\n"
    "\n"
    "\n"
    "def stop():\n"
    "    return 1\n"
)
GUIDE = (
    "# Guide\n\n## Install\n\nRun the installer.\nThen restart.\n\n## Use\n\nRun it.\n"
)
SETTINGS = f'API_KEY = "{TOKEN}"\nTIMEOUT = 30\n'
FILES = {"src/app.py": APP, "docs/guide.md": GUIDE, "src/settings.py": SETTINGS}
PLACEHOLDER = "‹reserved: known token #1›"


def anchors_of(indexing: Any, start: str, *quotes: str) -> Any:
    """The anchors of a finding that cites the quotes, read from one starting point."""
    corpus = indexing(FILES)
    claim = {
        "statement": "A fact.",
        "citations": [{"quote": quote} for quote in quotes],
    }
    observed, _ = corpus.observe("What?", [start], [indexing.answer(claim)])
    _, anchored = corpus.accumulate(observed)
    (finding,) = anchored.findings
    return corpus, finding.anchors


def test_every_anchor_is_in_place_in_the_state_it_was_anchored_in(
    indexing: Any,
) -> None:
    # On two lines, in a section, and over a placeholder of reserved text.
    for start, quotes in (
        ("main:src/app.py", ('def run():\n    """Run the job."""',)),
        ("main:docs/guide.md", ("Run the installer.", "Run it.")),
        ("main:src/settings.py", (f'API_KEY = "{PLACEHOLDER}"',)),
    ):
        corpus, anchors = anchors_of(indexing, start, *quotes)

        assert cited_in_place(anchors, corpus.reader)


def test_in_place_when_the_unit_changed_elsewhere(indexing: Any) -> None:
    _, anchors = anchors_of(indexing, "main:src/app.py", "def stop():")
    later = indexing({"src/app.py": APP.replace("    return 1\n", "    return 2\n")})

    assert cited_in_place(anchors, later.reader)


def test_not_in_place_when_the_cited_text_changed(indexing: Any) -> None:
    _, anchors = anchors_of(indexing, "main:src/app.py", "def stop():")
    later = indexing({"src/app.py": APP.replace("def stop():", "def stop(now):")})

    assert not cited_in_place(anchors, later.reader)


def test_not_in_place_when_text_above_moves_the_cited_text_in_its_unit(
    indexing: Any,
) -> None:
    _, anchors = anchors_of(indexing, "main:src/app.py", "return job()")
    later = indexing(
        {"src/app.py": APP.replace('"""Run the job."""', '"""Run the job, once."""')}
    )

    assert not cited_in_place(anchors, later.reader)


def test_not_in_place_when_the_unit_is_gone(indexing: Any) -> None:
    _, anchors = anchors_of(indexing, "main:src/app.py", "def stop():")
    later = indexing({"src/app.py": APP.replace("def stop():", "def halt():")})

    assert not cited_in_place(anchors, later.reader)


def test_in_place_only_when_every_anchor_is(indexing: Any) -> None:
    _, anchors = anchors_of(
        indexing, "main:docs/guide.md", "Run the installer.", "Run it."
    )
    later = indexing({"docs/guide.md": GUIDE.replace("Run it.", "Run it twice.")})

    assert len(anchors) == 2
    assert not cited_in_place(anchors, later.reader)


class Refusing:
    """A state whose unit has no text to show: excluded, not readable, or all reserved."""

    def __init__(self, reader: Any) -> None:
        self._reader = reader

    def unit(self, key: str) -> Any:
        return self._reader.unit(key)

    def text(self, unit: Any) -> ShownText:
        raise NothingToShow(unit.key)


def test_not_in_place_when_the_unit_has_no_text_to_show(indexing: Any) -> None:
    corpus, anchors = anchors_of(indexing, "main:src/app.py", "def stop():")

    assert not cited_in_place(anchors, Refusing(corpus.reader))


@pytest.mark.parametrize("cited", [TOKEN, PLACEHOLDER])
def test_text_reserved_by_the_current_rules_is_compared_hidden(
    indexing: Any, cited: str
) -> None:
    corpus, anchors = anchors_of(
        indexing, "main:src/settings.py", f'API_KEY = "{PLACEHOLDER}"'
    )
    # As rules that did not hide the key would have kept it.
    kept = tuple(
        dataclasses.replace(anchor, text=anchor.text.replace(PLACEHOLDER, cited))
        for anchor in anchors
    )

    assert cited_in_place(kept, corpus.reader) is (cited == PLACEHOLDER)
