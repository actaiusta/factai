"""A credential given to an `Authorization` field after a scheme, as in `Bearer <token>`."""

from collections.abc import Iterator, Sequence
from re import Match

from .expressions import Span, accepted, expression
from .http_words import AUTHORIZATION, BASIC, BEARER
from .placeholders import is_placeholder

# The characters of a token of the `Bearer` scheme of HTTP.
_CREDENTIAL = r"([A-Za-z0-9._~+/-]{8,}=*)"
_FORMS = (
    expression(rf"\b{BEARER}[ \t]+{_CREDENTIAL}"),
    # Any other scheme in the value of the field; `Basic` has a rule that decodes it.
    expression(
        rf"""{AUTHORIZATION}(?:\\?["'])?[ \t]*[:=][ \t]*\\?["']?"""
        rf"""(?!(?:{BASIC}|{BEARER})\b)[A-Za-z]+[ \t]+{_CREDENTIAL}"""
    ),
)


def find(text: str) -> Iterator[Span]:
    for form in _FORMS:
        yield from accepted(form, text, _credential)


def _credential(found: Match[str]) -> Sequence[Span]:
    value = found[1]
    # A run of letters alone is a word, as in `Bearer authentication`.
    has_letter = any(character.isalpha() for character in value)
    has_digit = any(character.isdigit() for character in value)
    if not (has_letter and has_digit) or is_placeholder(value):
        return ()
    return (found.span(1),)
