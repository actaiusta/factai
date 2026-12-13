"""The user and password written in an address, as in `scheme://user:password@host`."""

from collections.abc import Iterator, Sequence
from re import Match

from .expressions import SPACE_MEANINGS, Span, accepted
from .placeholders import is_placeholder

# A scheme starts only after a character that cannot be part of one: tried at
# every position, the search takes a time that grows with the square of the text.
_ADDRESS = r"(?:^|[^A-Za-z0-9+.-])[A-Za-z][A-Za-z0-9+.-]*://([^\s/?#@:]+:[^\s/?#@]+)@"
_ADDRESSES = tuple(spaces.expression(_ADDRESS) for spaces in SPACE_MEANINGS)


def find(text: str) -> Iterator[Span]:
    for addresses in _ADDRESSES:
        yield from accepted(addresses, text, _credentials)


def _credentials(found: Match[str]) -> Sequence[Span]:
    _, _, password = found[1].partition(":")
    return () if is_placeholder(password) else (found.span(1),)
