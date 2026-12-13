"""A user and password written in base64 for the `Basic` scheme of HTTP."""

import base64
import binascii
import re
from collections.abc import Iterator, Sequence
from re import Match

from .expressions import Span, accepted, expression
from .http_words import AUTHORIZATION, BASIC
from .placeholders import is_placeholder

_FORMS = (
    expression(rf"\b{BASIC}[ \t]+([A-Za-z0-9+/]{{4,}}={{0,2}})"),
    # A quote may be written with a backslash, as in JSON kept in a string.
    expression(
        rf"""{AUTHORIZATION}(?:\\?["'])?[ \t]*[:=][ \t]*\\?["']"""
        r"""([A-Za-z0-9+/]{8,}={0,2})\\?["']"""
    ),
)
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]")


def find(text: str) -> Iterator[Span]:
    for form in _FORMS:
        yield from accepted(form, text, _credentials)


def _credentials(found: Match[str]) -> Sequence[Span]:
    data = found[1].rstrip("=")
    try:
        decoded = base64.b64decode(data + "=" * (-len(data) % 4)).decode("utf-8")
    except (binascii.Error, UnicodeDecodeError):
        return ()
    # Without a colon there is no password, and an empty one is a placeholder.
    _, _, password = decoded.partition(":")
    if _CONTROL.search(decoded) is not None or is_placeholder(password):
        return ()
    return (found.span(1),)
