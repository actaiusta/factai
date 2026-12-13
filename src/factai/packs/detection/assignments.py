"""Values given to a name that says they are secret."""

import re
from collections.abc import Iterator, Sequence
from re import Match

from .characters import ASCII_SPACES
from .expressions import SPACE_MEANINGS, Spaces, Span, accepted, expression
from .placeholders import is_placeholder
from .secret_names import is_secret_name

_SHORTEST_VALUE = 8

# A name starts only after a character that cannot be part of one, and the type
# written after it stays on its line within 64 characters: the time stays linear.
# A quote may be written with a backslash, as in JSON kept in a string or in a
# notebook; the value then holds no backslash, so the one that closes it stays out.
_QUOTED = expression(
    r"""(?:^|[^A-Za-z0-9_.\-"'])(?:\\?["'])?([A-Za-z_][A-Za-z0-9_.-]*)(?:\\?["'])?"""
    r"""(?:[ \t]*:[ \t]*[A-Za-z_][A-Za-z0-9_.\[\]|, ]{0,63}?)?"""
    r"""[ \t]*[:=][ \t]*(?:\n[ \t]*)?[bBrRuU]{0,2}"""
    r"""(?:"([^"\n]{8,})"|'([^'\n]{8,})'|\\"([^"\\\n]{8,})\\"|\\'([^'\\\n]{8,})\\')"""
)
_UNQUOTED = expression(
    r"""(?m)^[ \t]*(?:export[ \t]+|-[ \t]+)?["']?([A-Za-z_][A-Za-z0-9_.-]*)["']?"""
    r"""[ \t]*[:=]([ \t]*)([^ \t\n"'][^\n]*)$"""
)
_NETRC = (
    r"\bmachine[ \t\n]+\S+[ \t\n]+(?:login[ \t\n]+\S+[ \t\n]+)?password[ \t\n]+(\S+)"
)
_NETRC_ENTRIES = tuple(spaces.expression(_NETRC) for spaces in SPACE_MEANINGS)

_COMMENT = re.compile(r"[ \t]#")
_OPENS_A_REFERENCE_OR_A_STRUCTURE = tuple("$[{(<=")
_CODE = re.compile(r"[(\[{]|==|=>|->|[ \t][-+*/%|&^=][ \t]")
_YAML_ANCHOR_OR_TAG = ("&", "!")
_WORD_END = re.compile(r"[ \t]")
_NAME = re.compile(r"[A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)*")


def find(text: str) -> Iterator[Span]:
    yield from accepted(_QUOTED, text, _quoted_value)
    yield from accepted(_UNQUOTED, text, _first_word_of_the_value)
    for entries in _NETRC_ENTRIES:
        yield from accepted(entries, text, _netrc_password)


def _quoted_value(found: Match[str]) -> Sequence[Span]:
    group = next(group for group in (2, 3, 4, 5) if found[group] is not None)
    if not is_secret_name(found[1]) or is_placeholder(found[group]):
        return ()
    return (found.span(group),)


def _netrc_password(found: Match[str]) -> Sequence[Span]:
    # No shortest length: the form of the entry says it is a password.
    return () if is_placeholder(found[1]) else (found.span(1),)


def _first_word_of_the_value(found: Match[str]) -> Sequence[Span]:
    value = found[3]
    if not is_secret_name(found[1]) or (found[2] and value.startswith("#")):
        return ()
    comment = _COMMENT.search(value)
    if comment is not None:
        value = value[: comment.start()]
    value = value.rstrip(ASCII_SPACES)
    if (
        value.startswith(_OPENS_A_REFERENCE_OR_A_STRUCTURE)
        or _CODE.search(value) is not None
    ):
        return ()
    words = {_first_word(value, spaces) for spaces in SPACE_MEANINGS}
    return [
        (found.start(3) + start, found.start(3) + end)
        for start, end in sorted(words)
        if _is_a_secret(value[start:end])
    ]


def _first_word(value: str, spaces: Spaces) -> Span:
    """Return where the first word is, after a YAML anchor or tag if one precedes a word."""
    start = 0
    anchor = spaces.first_word.match(value)
    # Nothing after it: the value may be a password that starts with `!` or `&`.
    if (
        value.startswith(_YAML_ANCHOR_OR_TAG)
        and anchor is not None
        and anchor.end() < len(value)
    ):
        start = anchor.end()
    end = _WORD_END.search(value, start)
    return start, len(value) if end is None else end.start()


def _is_a_secret(word: str) -> bool:
    name = word[:-1] if word.endswith((",", ";")) else word
    if _NAME.fullmatch(name) is not None and (
        is_secret_name(name) or "." in name or name != word
    ):
        # A variable, as in `self.password = password`.
        return False
    return len(word) >= _SHORTEST_VALUE and not is_placeholder(word)
