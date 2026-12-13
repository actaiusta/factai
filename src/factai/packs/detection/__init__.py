"""The detection of reserved text: what must not leave factai as it is written."""

from collections.abc import Callable, Iterator

from . import (
    assignments,
    authorization_credentials,
    basic_credentials,
    delimiters,
    entropy,
    known_tokens,
    private_keys,
    url_credentials,
)
from .candidates import Candidate, CandidateKind
from .delimiters import imitates_prompt_delimiter
from .expressions import Span
from .merging import merged

# Grows with every change of an expression, a table, a secret name, an excluded
# case or a label: texts obscured with other rules must not pass for current ones.
INCLUDED_RULES_VERSION = 2

_FINDERS: tuple[tuple[CandidateKind, Callable[[str], Iterator[Span]]], ...] = (
    (CandidateKind.PRIVATE_KEY, private_keys.find),
    (CandidateKind.URL_CREDENTIALS, url_credentials.find),
    (CandidateKind.KNOWN_TOKEN, known_tokens.find),
    (CandidateKind.SECRET_ASSIGNMENT, assignments.find),
    (CandidateKind.BASIC_CREDENTIALS, basic_credentials.find),
    (
        CandidateKind.AUTHORIZATION_CREDENTIALS,
        authorization_credentials.find,
    ),
    (CandidateKind.HIGH_ENTROPY, entropy.find),
    (CandidateKind.PROMPT_DELIMITER, delimiters.find),
)

__all__ = [
    "INCLUDED_RULES_VERSION",
    "Candidate",
    "CandidateKind",
    "detect",
    "imitates_prompt_delimiter",
]


def detect(text: str) -> tuple[Candidate, ...]:
    """Return the reserved stretches of a text, in its order, none overlapping another.

    The result depends on the text and on the version of the rules alone.
    """
    return merged(
        Candidate(start, end, kind)
        for kind, find in _FINDERS
        for start, end in find(text)
    )
