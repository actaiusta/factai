"""Errors of a lens."""

from enum import Enum


class LensProblem(Enum):
    """Why a file is not a lens."""

    NOT_UTF8 = "not_utf8"
    NO_HEADER = "no_header"
    UNREADABLE_HEADER = "unreadable_header"
    WRONG_HEADER = "wrong_header"
    EMPTY_BODY = "empty_body"


class LensError(Exception):
    """The file is not a lens. It carries no text of the file."""

    def __init__(self, problem: LensProblem, key: str | None = None) -> None:
        super().__init__(problem, key)
        self.problem = problem
        # The key of the header that is missing or holds a value it does not admit.
        self.key = key
