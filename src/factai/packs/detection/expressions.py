"""How the expressions of the rules are compiled and searched."""

import re
from collections.abc import Callable, Iterator, Sequence

from .characters import ASCII_SPACES, LISTED_SPACES

Span = tuple[int, int]


def expression(pattern: str, flags: int = 0) -> re.Pattern[str]:
    """Compile a pattern whose word boundary separates ASCII letters, digits and `_`.

    A token written right after a letter that is not ASCII is then still found.
    """
    return re.compile(pattern, flags | re.ASCII)


class Spaces:
    """One meaning of «space»."""

    def __init__(self, characters: str) -> None:
        self.characters = characters
        self._in_class = "".join(rf"\U{ord(space):08x}" for space in characters)
        # A run of characters that are not spaces, with the spaces that follow it.
        self.first_word = self.expression(r"\S+[\s]*")
        self.long_words = self.expression(r"\S{20,}")

    def expression(self, pattern: str) -> re.Pattern[str]:
        """Compile a pattern in which `\\s` and `\\S` have this meaning.

        `\\s` must be written inside a class and `\\S` outside one.
        """
        return expression(
            pattern.replace(r"\S", f"[^{self._in_class}]").replace(
                r"\s", self._in_class
            )
        )


# Each meaning reserves text the other leaves in view, so every step that depends
# on what a space is runs with both.
SPACE_MEANINGS = (Spaces(ASCII_SPACES), Spaces(LISTED_SPACES))


def accepted(
    pattern: re.Pattern[str],
    text: str,
    reserved_by: Callable[[re.Match[str]], Sequence[Span]],
) -> Iterator[Span]:
    """Yield what ``reserved_by`` keeps of each match; no span means a discarded match.

    A discarded match does not consume the text: the search resumes one character
    after its start, or what it covered would stay in view.
    """
    position = 0
    while (found := pattern.search(text, position)) is not None:
        spans = reserved_by(found)
        yield from spans
        position = (
            found.end() if spans and found.end() > found.start() else found.start() + 1
        )
