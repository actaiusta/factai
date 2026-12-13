"""Private keys: from the line that opens one to the line that closes it."""

from collections.abc import Iterator

from .expressions import Span, expression

# Without a closing line the key runs to the end of the text: a key cut short is
# still a key.
_PRIVATE_KEY = expression(
    r"(?s)-----BEGIN [A-Z0-9 ]*PRIVATE KEY(?: BLOCK)?-----"
    r"(?:.*?-----END [A-Z0-9 ]*PRIVATE KEY(?: BLOCK)?-----|.*)"
)


def find(text: str) -> Iterator[Span]:
    return (found.span() for found in _PRIVATE_KEY.finditer(text))
