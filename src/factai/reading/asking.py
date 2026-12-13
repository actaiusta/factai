"""What is asked: a question, and the units the reading starts from."""

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum

from factai.corpus import StateReader, hidden_form, hidden_line

LONGEST_QUESTION = 4000
MOST_STARTING_POINTS = 20
_SPACES = re.compile(r"[ \t\n\r]+")


class InputProblem(Enum):
    """Why what was asked is not taken."""

    NOT_A_TEXT = "not_a_text"
    NO_QUESTION = "no_question"
    QUESTION_TOO_LONG = "question_too_long"
    NO_STARTING_POINT = "no_starting_point"
    TOO_MANY_STARTING_POINTS = "too_many_starting_points"
    UNKNOWN_STARTING_POINT = "unknown_starting_point"


class InputRefused(Exception):
    """What was asked is not taken. It names a starting point, never the question."""

    def __init__(self, problem: InputProblem, key: str | None = None) -> None:
        super().__init__(problem, key)
        self.problem = problem
        # The starting point that is no unit of the state.
        self.key = key


@dataclass(frozen=True)
class Asked:
    """A question with its reserved text hidden, and where to start reading."""

    question: str
    # Whole keys, each once, in the order of their code points.
    starting_points: tuple[str, ...]


def normalised(question: str) -> str:
    """Return the question as it is used everywhere: hidden first, then on one line."""
    try:
        question.encode("utf-8")
    except UnicodeEncodeError:
        # Bytes of the command line that are no text. Not chained: the encoding
        # error holds the question.
        raise InputRefused(InputProblem.NOT_A_TEXT) from None
    # Hidden as it was written: the rules look at lines, and the lines go next.
    hidden = hidden_form(question)
    line = _SPACES.sub(" ", unicodedata.normalize("NFC", hidden)).strip(" ")
    return hidden_line(line)


def asked(question: str, starting_points: Iterable[str], reader: StateReader) -> Asked:
    """Return what is asked, within its limits; raise InputRefused."""
    text = normalised(question)
    if not text:
        raise InputRefused(InputProblem.NO_QUESTION)
    if len(text) > LONGEST_QUESTION:
        raise InputRefused(InputProblem.QUESTION_TOO_LONG)
    keys = tuple(sorted(set(starting_points)))
    if not keys:
        raise InputRefused(InputProblem.NO_STARTING_POINT)
    if len(keys) > MOST_STARTING_POINTS:
        raise InputRefused(InputProblem.TOO_MANY_STARTING_POINTS)
    for key in keys:
        if reader.unit(key) is None:
            raise InputRefused(InputProblem.UNKNOWN_STARTING_POINT, key)
    return Asked(text, keys)
