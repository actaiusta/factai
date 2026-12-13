"""The reading of the reply of the model: one JSON object, whole or cut by the service."""

import json
from enum import Enum
from typing import NoReturn

_WHITESPACE = " \t\n\r"
# What tells that a number or a word is whole: cut in two, 12 still reads as a number.
_AFTER_AN_ELEMENT = (",", "]")
_AFTER_A_MEMBER = (",", "}")
# A reply that follows the contract has 6 levels: deeper than this, it is not read.
_DEEPEST = 100
# The list of claims is the third level of a reply.
_LEVELS_ABOVE_A_CLAIM = 3


class ReplyProblem(Enum):
    """Why a reply cannot be read; the value is the message sent back to the model."""

    # What models get wrong when they copy code into a string: measured on the
    # replies lost in six runs, all held a double quote or a line break as it is.
    NOT_JSON = (
        'the reply is not valid JSON; in a string, write a double quote as \\" and a'
        " line break as \\n"
    )
    NOT_AN_OBJECT = "the reply is not a JSON object"
    NO_ANSWER = 'the object has no "answer" object'
    NO_CLAIMS = '"answer" has no "claims" list'


class ReplyUnreadable(Exception):
    """The reply does not follow the contract. It carries no text of the reply."""

    def __init__(self, problem: ReplyProblem) -> None:
        super().__init__(problem)
        self.problem = problem

    @property
    def message(self) -> str:
        """What the request of a correction tells the model."""
        return self.problem.value


def _not_json(constant: str) -> NoReturn:
    raise ValueError("not a JSON value")


# `NaN` and `Infinity` are not JSON, though the decoder would take them.
_DECODER = json.JSONDecoder(parse_constant=_not_json)
_UNREADABLE = object()
_NOT_JSON = object()


def read_reply(text: str) -> tuple[object, ...]:
    """Return the elements of the list of claims; raise ReplyUnreadable."""
    written = _parsed(text)
    if written is _NOT_JSON:
        raise ReplyUnreadable(ReplyProblem.NOT_JSON)
    if not isinstance(written, dict):
        raise ReplyUnreadable(ReplyProblem.NOT_AN_OBJECT)
    answer = written.get("answer")
    if not isinstance(answer, dict):
        raise ReplyUnreadable(ReplyProblem.NO_ANSWER)
    claims = answer.get("claims")
    if not isinstance(claims, list):
        raise ReplyUnreadable(ReplyProblem.NO_CLAIMS)
    return tuple(claims)


def complete_elements(text: str) -> tuple[object, ...]:
    """Return the claims a cut reply holds whole, in their order.

    Nothing is completed: a claim the model did not finish would be one that no
    whole reply holds.
    """
    opening = text.find("{")
    if opening < 0:
        return ()
    answer = _member(text, opening, "answer")
    if answer is None or text[answer : answer + 1] != "{":
        return ()
    claims = _member(text, answer, "claims")
    if claims is None or text[claims : claims + 1] != "[":
        return ()
    found = []
    position = _past_spaces(text, claims + 1)
    while True:
        element = _whole_value(text, position, _AFTER_AN_ELEMENT)
        if element is None or not _can_be_kept(element[0], _LEVELS_ABOVE_A_CLAIM):
            break
        value, after = element
        found.append(value)
        if text[after : after + 1] != ",":
            break
        position = _past_spaces(text, after + 1)
    return tuple(found)


def _parsed(text: str) -> object:
    """Read the text as JSON, or else its part from the first brace to the last."""
    opening, closing = text.find("{"), text.rfind("}")
    found = _NOT_JSON
    for written in (text, text[opening : closing + 1]):
        try:
            value = _DECODER.decode(written)
        except ValueError:
            continue
        except RecursionError:
            # Brackets nested deeper than the decoder follows: JSON, but not kept.
            found = _UNREADABLE
            continue
        return value if _can_be_kept(value, 0) else _UNREADABLE
    return found


def _member(text: str, opening: int, name: str) -> int | None:
    """Return where the value of a member of the object opened at ``opening`` starts.

    The members before it are passed over only if their values are whole.
    """
    position = _past_spaces(text, opening + 1)
    while True:
        key = _value(text, position)
        if key is None or type(key[0]) is not str:
            return None
        position = _past_spaces(text, key[1])
        if text[position : position + 1] != ":":
            return None
        position = _past_spaces(text, position + 1)
        if key[0] == name:
            return position
        passed = _whole_value(text, position, _AFTER_A_MEMBER)
        if passed is None or text[passed[1] : passed[1] + 1] != ",":
            return None
        position = _past_spaces(text, passed[1] + 1)


def _whole_value(
    text: str, position: int, closing: tuple[str, str]
) -> tuple[object, int] | None:
    """Return the value written at a position and where the text goes on after it."""
    found = _value(text, position)
    if found is None:
        return None
    value, end = found
    after = _past_spaces(text, end)
    closes_itself = type(value) in (dict, list, str)
    if not closes_itself and text[after : after + 1] not in closing:
        return None
    return value, after


def _value(text: str, position: int) -> tuple[object, int] | None:
    try:
        value, end = _DECODER.raw_decode(text, position)
    except (ValueError, RecursionError):
        return None
    return value, end


def _can_be_kept(value: object, levels_above: int) -> bool:
    """Tell whether a value read from a reply can be written again, here or in the archive.

    Not when a text of it is not Unicode (half of a surrogate pair, written as an
    escape), nor when it is nested deeper than a reply ever needs.
    """
    waiting = [(value, levels_above + 1)]
    while waiting:
        one, level = waiting.pop()
        if level > _DEEPEST:
            return False
        if isinstance(one, dict):
            waiting.extend((key, level) for key in one)
            waiting.extend((member, level + 1) for member in one.values())
        elif isinstance(one, list):
            waiting.extend((member, level + 1) for member in one)
        elif isinstance(one, str):
            try:
                one.encode("utf-8")
            except UnicodeEncodeError:
                return False
    return True


def _past_spaces(text: str, position: int) -> int:
    while text[position : position + 1] in _WHITESPACE and position < len(text):
        position += 1
    return position
