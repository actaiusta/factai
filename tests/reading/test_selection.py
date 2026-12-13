"""Tests of the direct policy: which starting points are read, in which order, and why not."""

from typing import Any

from factai.corpus import Limits
from factai.reading import Cause, Outcome, Phase, Status, Step, prompt, size_as_reading
from factai.reading.estimate import tokens

APP = '''"""An application."""


class Session:
    """Keeps a connection."""

    def send(self, request):
        return self.adapter.send(request)

    def close(self):
        self.adapter.close()


def helper():
    return Session()
'''
GUIDE = "# Guide\n\nIntro.\n\n## Zebra\n\nStripes.\n\n### Apple\n\nFruit.\n\n## Use\n\nRun.\n"
OPEN_KEY = (
    "# Notes\n\n-----BEGIN PRIVATE KEY-----\n"
    "MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQC7VJTUt9Us8cKj\n\n"
    "## Later\n\nMore text.\n"
)
SESSION = "main:src/app.py::Session"
SEND = "main:src/app.py::Session.send"
CLOSE = "main:src/app.py::Session.close"
HELPER = "main:src/app.py::helper"
QUESTION = "What does it do?"


def tried(planned: Any) -> list[tuple[str, Outcome, str | None, int | None]]:
    return [
        (step.start, step.outcome, step.via, step.reading) for step in planned.steps
    ]


def test_method_asked_with_its_class_is_not_read_twice(indexing: Any) -> None:
    corpus = indexing({"src/app.py": APP})

    planned = corpus.plan(QUESTION, [SEND, HELPER, SESSION, CLOSE])

    assert tried(planned) == [
        (SESSION, Outcome.READ, None, 1),
        (HELPER, Outcome.READ, None, 2),
        (CLOSE, Outcome.CONTAINED, SESSION, None),
        (SEND, Outcome.CONTAINED, SESSION, None),
    ]
    assert [one.record.key for one in planned.readings] == [SESSION, HELPER]


def test_method_is_read_when_its_class_does_not_fit(indexing: Any) -> None:
    """Dropped before the class is tried, the method would not be read at all."""
    corpus = indexing({"src/app.py": APP + "\n\nclass Big:\n" + "    x = 1\n" * 900})
    big = "main:src/app.py::Big"
    whole = corpus.plan(QUESTION, [big, SESSION, SEND])
    sizes = {step.start: step.size for step in whole.steps}
    instructions = whole.identity.budget.instructions
    # A context whose budget holds the method and neither class.
    budget = sizes[SESSION] - 1
    context = instructions + 6000 + -(-budget * 1000 // 600)

    planned = corpus.plan(
        QUESTION, [big, SESSION, SEND], settings=indexing.model(context)
    )

    assert planned.identity.budget.reading == budget
    assert tried(planned) == [
        (big, Outcome.NOT_READ_BUDGET, None, None),
        (SESSION, Outcome.NOT_READ_BUDGET, None, None),
        (SEND, Outcome.READ, None, 1),
    ]
    assert [step.size for step in planned.steps[:2]] == [sizes[big], sizes[SESSION]]


def test_section_is_read_after_the_section_it_is_in_whatever_their_names(
    indexing: Any,
) -> None:
    """In the order of the keys `apple` comes first, and would be sent twice."""
    corpus = indexing({"docs/guide.md": GUIDE})
    apple, zebra = "main:docs/guide.md::apple", "main:docs/guide.md::zebra"

    planned = corpus.plan(QUESTION, [apple, zebra])

    assert tried(planned) == [
        (zebra, Outcome.READ, None, 1),
        (apple, Outcome.CONTAINED, zebra, None),
    ]


def test_units_of_two_documents_never_contain_one_another(indexing: Any) -> None:
    """Their stretches are counted each in its own document, and may be the same numbers."""
    corpus = indexing({"a.txt": "Same text.\n", "b.txt": "Same text.\n"})

    planned = corpus.plan(QUESTION, ["main:a.txt", "main:b.txt"])

    assert tried(planned) == [
        ("main:a.txt", Outcome.READ, None, 1),
        ("main:b.txt", Outcome.READ, None, 2),
    ]


def test_starting_points_that_cannot_be_shown_are_settled_before_any_reading(
    indexing: Any,
) -> None:
    corpus = indexing(
        {
            "src/app.py": APP,
            "uv.lock": "version = 1\n",
            "notes.md": OPEN_KEY,
            "large.txt": "word " * 400_000,
        },
        limits=Limits(detection_s=0.01),
    )
    (all_reserved,) = [
        unit.key for unit in corpus.reader.units("notes.md") if not unit.has_text
    ]

    planned = corpus.plan(
        QUESTION, [SEND, "main:uv.lock", all_reserved, "main:large.txt"]
    )

    assert planned.steps == (
        Step(Phase.SELECTION, "main:large.txt", Outcome.UNAVAILABLE, "reserved"),
        Step(Phase.SELECTION, all_reserved, Outcome.UNAVAILABLE, "reserved"),
        Step(Phase.SELECTION, "main:uv.lock", Outcome.EXCLUDED, "lockfile"),
        Step(Phase.READING, SEND, Outcome.READ, size=planned.steps[3].size, reading=1),
    )


def test_size_of_a_reading_is_that_of_what_is_sent_for_it(indexing: Any) -> None:
    corpus = indexing({"src/app.py": APP})

    planned = corpus.plan(QUESTION, [SEND, HELPER])

    blocks = [one.block for one in planned.readings]
    assert [step.size for step in planned.steps] == [tokens(block) for block in blocks]
    assert planned.total == sum(tokens(block) for block in blocks)
    # Opening line, text, closing line: more than the text alone.
    assert all(tokens(one.block) > tokens(one.text) for one in planned.readings)


def test_size_a_unit_would_have_as_a_reading_is_the_one_it_has_when_it_is_read(
    indexing: Any,
) -> None:
    corpus = indexing({"src/app.py": APP, "notes.md": OPEN_KEY})
    planned = corpus.plan(QUESTION, [HELPER, SEND])
    # In the order they are read: the keys in the order of their code points.
    units = [corpus.reader.unit(key) for key in (SEND, HELPER)]
    (hidden,) = [unit for unit in corpus.reader.units("notes.md") if not unit.has_text]

    sizes = [
        size_as_reading(unit, number) for number, unit in enumerate(units, start=1)
    ]

    assert sizes == [step.size for step in planned.steps]
    assert size_as_reading(hidden, 1) is None


KEY_LINE = "MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQC7VJTUt9Us8cKj\n"
TOKEN = "ghp_" + "a1B2c3D4e5F6g7H8i9J0" + "k1L2m3N4o5P6q7R8"
# Texts whose length or last character a size known before reading could get wrong.
UNUSUAL = {
    "crlf.py": "def b():\r\n    return 2\r\n\r\n\r\nclass C:\r\n    def d(self):\r\n        pass\r\n",
    "unended.py": "def a():\n    return 1",
    "letters.py": 'def greet():\n    """Ciao, perché: 日本語 😀."""\n    return "àèìòù"\n',
    "inside_key.md": (
        "# Notes\n\n-----BEGIN PRIVATE KEY-----\n"
        + KEY_LINE
        + "## Later\n"
        + KEY_LINE
        + "-----END PRIVATE KEY-----\nAfter the key.\n"
    ),
    "token_at_end.md": f"# Keys\n\nThe token is {TOKEN}",
}


def test_size_known_before_reading_is_the_size_of_the_reading_sent(
    indexing: Any,
) -> None:
    corpus = indexing(UNUSUAL)
    units = [unit for path in UNUSUAL for unit in corpus.reader.units(path)]
    shown = {unit.key: corpus.reader.text(unit) for unit in units if unit.has_text}

    known = [size_as_reading(unit, 12) for unit in units]
    sent = [
        tokens(
            prompt.reading_block(12, unit.key, unit.lines, text.text, text.fingerprint)
        )
        if (text := shown.get(unit.key)) is not None and unit.lines is not None
        else None
        for unit in units
    ]

    assert known == sent
    # Among them a section that starts inside a key, and texts with and without
    # a line end at the end.
    assert any(text.dropped_after_first for text in shown.values())
    assert {text.text.endswith("\n") for text in shown.values()} == {True, False}


def test_with_nothing_that_can_be_shown_the_model_is_not_called(indexing: Any) -> None:
    corpus = indexing({"uv.lock": "version = 1\n", "notes.md": OPEN_KEY})
    (all_reserved,) = [
        unit.key for unit in corpus.reader.units("notes.md") if not unit.has_text
    ]

    observed, provider = corpus.observe(QUESTION, ["main:uv.lock", all_reserved])

    assert (observed.status, observed.cause) == (Status.DEGRADED, Cause.NOTHING_TO_READ)
    assert (provider.requests, observed.record.requests, observed.texts) == ((), (), {})


def test_with_nothing_that_fits_the_budget_the_model_is_not_called(
    indexing: Any,
) -> None:
    corpus = indexing({"src/app.py": APP, "uv.lock": "version = 1\n"})
    start = [SESSION, "main:uv.lock"]
    instructions = corpus.plan(QUESTION, start).identity.budget.instructions
    settings = indexing.model(instructions + 6000 + 20)

    observed, provider = corpus.observe(QUESTION, start, settings=settings)

    assert observed.identity.budget.reading == 12
    assert (observed.status, observed.cause) == (Status.INTERRUPTED, Cause.BUDGET)
    assert (provider.requests, observed.record.readings) == ((), ())
