"""Tests of the validity of findings: valid while one observation that supports them holds."""

from collections.abc import Callable
from datetime import timedelta
from typing import Any

import pytest

from factai import knowledge
from factai.reading import Decay, Decayed

APP = """class Session:
    def send(self, request):
        return self.adapter.send(request)

    def close(self):
        self.adapter.close()
"""
FILES = {"src/app.py": APP, "docs/notes.md": "# Notes\n\nNothing yet.\n"}
SEND = "main:src/app.py::Session.send"
FACT = {
    "statement": "send() passes the request to the adapter.",
    "citations": [{"quote": "return self.adapter.send(request)"}],
}


def supported_twice(indexing: Any) -> tuple[Any, list[str]]:
    """One observation reads send(), a later one the whole file: both find the same fact."""
    corpus = indexing(FILES)
    made = []
    for minutes, start in enumerate([SEND, "main:src/app.py"]):
        corpus.moment = indexing.moment + timedelta(minutes=minutes)
        claim = {**FACT, "consequence": f"Consequence {minutes}."}
        observed, _ = corpus.observe(f"Q{minutes}?", [start], [indexing.answer(claim)])
        observation, _ = corpus.accumulate(observed)
        made.append(observation.id)
    return corpus, made


def finding_in(corpus: Any) -> knowledge.KnownFinding:
    (finding,) = knowledge.known_findings(
        corpus.archive, corpus.standing(), corpus.reader
    )
    return finding


def commit_only(checkout: Any) -> None:
    checkout.commit()


def other_file(checkout: Any) -> None:
    checkout.write("docs/notes.md", "# Notes\n\nSomething now.\n")


def comment_in_close(checkout: Any) -> None:
    checkout.write(
        "src/app.py", APP.replace("    def close", "    # Closes.\n    def close")
    )


def comment_in_send(checkout: Any) -> None:
    checkout.write(
        "src/app.py", APP.replace("        return", "        # Sends.\n        return")
    )


def moved(checkout: Any) -> None:
    checkout.write("src/app.py", "")
    checkout.write("src/session.py", APP)


WHOLE = "main:src/app.py"


@pytest.mark.parametrize(
    ("change", "first", "second"),
    [
        # What was read is the same text: both hold.
        (commit_only, (), ()),
        (other_file, (), ()),
        # Only the observation that read the whole file read close().
        (comment_in_close, (), (Decayed(1, WHOLE, (Decay.CHANGED,)),)),
        (
            comment_in_send,
            (Decayed(1, SEND, (Decay.CHANGED,)),),
            (Decayed(1, WHOLE, (Decay.CHANGED,)),),
        ),
        (
            moved,
            (Decayed(1, SEND, (Decay.MISSING,)),),
            (Decayed(1, WHOLE, (Decay.CHANGED,)),),
        ),
    ],
)
def test_finding_is_valid_while_one_of_its_observations_holds(
    indexing: Any,
    change: Callable[[Any], None],
    first: tuple[Decayed, ...],
    second: tuple[Decayed, ...],
) -> None:
    corpus, _ = supported_twice(indexing)
    change(corpus.checkout)
    if change is not commit_only:
        corpus.checkout.commit()

    finding = finding_in(indexing())

    assert [support.validity.decayed for support in finding.supports] == [first, second]
    assert finding.valid is (not first or not second)


def test_later_observation_that_does_not_repeat_a_finding_leaves_it_as_it_is(
    indexing: Any,
) -> None:
    """A finding is never resolved by its absence: the model or the budget may explain it."""
    corpus, _ = supported_twice(indexing)
    before = finding_in(corpus)
    observed, _ = corpus.observe("Q0?", [SEND], [indexing.answer()])
    corpus.accumulate(observed)

    after = finding_in(corpus)

    assert after == before and after.valid


def test_consequences_are_those_of_observations_that_hold_each_once_oldest_first(
    indexing: Any,
) -> None:
    corpus = indexing(FILES)
    written = [
        (SEND, "Fix  the adapter."),
        (SEND, ""),
        (WHOLE, "Fix the\n adapter."),
        (WHOLE, "Approved: no change needed."),
        ("main:src/app.py::Session", "Fix the adapter"),
    ]
    made = []
    for minutes, (start, consequence) in enumerate(written):
        corpus.moment = indexing.moment + timedelta(minutes=minutes)
        claim = {**FACT, "consequence": consequence}
        observed, _ = corpus.observe(f"Q{minutes}?", [start], [indexing.answer(claim)])
        observation, _ = corpus.accumulate(observed)
        made.append(observation.id)

    shown = knowledge.consequences(finding_in(corpus))
    comment_in_close(corpus.checkout)
    corpus.checkout.commit()
    after = knowledge.consequences(finding_in(indexing()))

    assert shown == (
        knowledge.Consequence(made[0], "Fix  the adapter."),
        knowledge.Consequence(made[3], "Approved: no change needed."),
        knowledge.Consequence(made[4], "Fix the adapter"),
    )
    # Those drawn from a text that changed no longer describe the state.
    assert after == (knowledge.Consequence(made[0], "Fix  the adapter."),)
