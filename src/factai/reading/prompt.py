"""The texts of a request to the model, built from what is recorded and nothing else."""

from collections.abc import Iterable

from .asking import Asked

_QUESTION = "=== QUESTION ==="
_STARTING_POINTS = "=== STARTING POINTS ==="
_END_INPUT = "=== END INPUT ==="
_LINE_END = "\n"
# Parts of one message are separated by an empty line.
_BETWEEN_PARTS = "\n\n"
# Too few digits to stand for the text: they only tell a reader which reading it is.
_HEADER_DIGITS = 12
# Enough digits that no text can hold the closing line of its own reading.
_CLOSING_DIGITS = 32


def input_part(asked: Asked) -> str:
    """Return the part of the user message that says what is asked."""
    lines = [_QUESTION, asked.question, _STARTING_POINTS]
    lines.extend(asked.starting_points)
    lines.append(_END_INPUT)
    return _LINE_END.join(lines)


def reading_block(
    number: int, key: str, lines: tuple[int, int], text: str, fingerprint: str
) -> str:
    """Return a reading as it is sent: its text between the two lines that delimit it."""
    opening, closing = _delimiters(number, key, lines, fingerprint)
    # A line end added here is not part of the reading.
    separator = "" if text.endswith(_LINE_END) else _LINE_END
    return f"{opening}{_LINE_END}{text}{separator}{closing}"


def reading_block_length(
    number: int,
    key: str,
    lines: tuple[int, int],
    fingerprint: str,
    characters: int,
    ends_with_line_end: bool,
) -> int:
    """Return how many characters reading_block gives for a text of this length and end."""
    opening, closing = _delimiters(number, key, lines, fingerprint)
    separator = 0 if ends_with_line_end else len(_LINE_END)
    return len(opening) + len(_LINE_END) + characters + separator + len(closing)


def _delimiters(
    number: int, key: str, lines: tuple[int, int], fingerprint: str
) -> tuple[str, str]:
    first, last = lines
    opening = (
        f"=== R{number} · {key} · full · fp {fingerprint[:_HEADER_DIGITS]}"
        f" · lines {first}-{last} ==="
    )
    closing = f"=== END R{number} · fp {fingerprint[:_CLOSING_DIGITS]} ==="
    return opening, closing


def message(parts: Iterable[str]) -> str:
    """Return a message made of its parts."""
    return _BETWEEN_PARTS.join(parts)


def correction(error: str, schema: str) -> str:
    """Return the message that asks again for a reply that could not be read."""
    return (
        f"Your previous reply could not be read: {error}. Reply again with one JSON"
        f" object that follows this schema:{_LINE_END}{schema}"
    )
