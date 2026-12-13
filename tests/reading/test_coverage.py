"""Tests of the coverage: what an observation says of each unit of the state."""

from typing import Any

from factai.corpus import Limits
from factai.providers import ErrorKind, ProviderError
from factai.reading import CoverageOutcome, Covered

TOKEN = "ghp_" + "a1B2c3D4e5F6g7H8i9J0" + "k1L2m3N4o5P6q7R8"
APP = f'''"""An application."""


class Session:
    key = "{TOKEN}"

    def send(self, request):
        return request


def helper():
    return Session()
'''
OPEN_KEY = (
    "# Notes\n\n-----BEGIN PRIVATE KEY-----\n"
    "MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQC7VJTUt9Us8cKj\n\n"
    "## Later\n\nMore text.\n"
)
SESSION = "main:src/app.py::Session"
QUESTION = "What does it do?"


def read(key: str, via: str, placeholders: bool) -> Covered:
    return Covered(key, CoverageOutcome.READ, None, "full", via, placeholders)


def test_units_inside_what_was_sent_are_read_and_every_absence_has_its_reason(
    indexing: Any,
) -> None:
    corpus = indexing(
        {
            "src/app.py": APP,
            "uv.lock": "version = 1\n",
            "web/app.min.js": "var a=1;\n",
            "large.txt": "word " * 400_000,
            "README.md": "# Project\n\nIntro.\n",
        },
        limits=Limits(detection_s=0.01),
    )

    observed, _ = corpus.observe(
        QUESTION, [SESSION, "main:uv.lock"], [indexing.answer()]
    )

    # The module, `helper` and the README were not sent: they have no row, and are
    # counted among the units never shown.
    assert observed.record.coverage == (
        Covered("main:large.txt", CoverageOutcome.UNAVAILABLE, "reserved"),
        read(SESSION, SESSION, True),
        read(f"{SESSION}.key", SESSION, True),
        read(f"{SESSION}.send", SESSION, False),
        Covered("main:uv.lock", CoverageOutcome.EXCLUDED, "lockfile"),
        Covered("main:web/app.min.js", CoverageOutcome.EXCLUDED, "not_for_reading"),
    )


def test_starting_point_left_out_for_the_budget_says_so_unless_a_reading_holds_it(
    indexing: Any,
) -> None:
    corpus = indexing({"src/app.py": APP, "big.txt": "word " * 20_000})
    settings = indexing.model(12288)

    observed, _ = corpus.observe(
        QUESTION, [SESSION, "main:big.txt"], [indexing.answer()], settings=settings
    )

    by_key = {one.key: one.outcome for one in observed.record.coverage}
    assert by_key["main:big.txt"] is CoverageOutcome.NOT_READ_BUDGET
    assert by_key[SESSION] is CoverageOutcome.READ


def test_unit_with_nothing_to_show_is_unavailable_alone_and_read_inside_a_reading(
    indexing: Any,
) -> None:
    """Sent inside the text of another unit, its placeholder was received by the model."""
    corpus = indexing({"notes.md": OPEN_KEY})
    (hidden,) = [
        unit.key for unit in corpus.reader.units("notes.md") if not unit.has_text
    ]

    alone, _ = corpus.observe(QUESTION, [hidden])
    inside, _ = corpus.observe(QUESTION, [hidden, "main:notes.md"], [indexing.answer()])

    assert alone.record.coverage == (
        Covered(hidden, CoverageOutcome.UNAVAILABLE, "reserved"),
    )
    assert read(hidden, "main:notes.md", True) in inside.record.coverage


def test_without_a_reply_of_the_model_nothing_counts_as_read(indexing: Any) -> None:
    corpus = indexing({"src/app.py": APP, "uv.lock": "version = 1\n"})

    observed, _ = corpus.observe(
        QUESTION, [SESSION], [ProviderError(ErrorKind.TIMEOUT)]
    )

    # What was sent stays in the record: it tells what left the machine.
    assert [one.key for one in observed.record.readings] == [SESSION]
    assert observed.record.coverage == (
        Covered("main:uv.lock", CoverageOutcome.EXCLUDED, "lockfile"),
    )
