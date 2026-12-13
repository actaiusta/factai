"""How long texts of the model and of the corpus are cut in the console, and how a moment is written."""

from datetime import UTC, datetime

# What the archive keeps whole is shown up to here: a reply cannot fill the console.
LONGEST = 300
# The start of a claim in a list of claims.
START = 60
ELLIPSIS = "…"


def shortened(text: str, longest: int = LONGEST) -> str:
    return text if len(text) <= longest else text[:longest] + ELLIPSIS


def first_line(text: str) -> str:
    return text.split("\n", 1)[0]


def started(text: str) -> str:
    """The start of a text on one line: its first line, cut short."""
    line = first_line(text)
    if len(line) > START:
        return line[:START] + ELLIPSIS
    return line + ELLIPSIS if line != text else line


def text_lines(text: str) -> list[str]:
    """The lines of a text as a document has them: split at line ends only."""
    lines = text.split("\n")
    return lines[:-1] if lines[-1] == "" and len(lines) > 1 else lines


def written_lines(lines: tuple[int, int]) -> str:
    """Lines as written: `158` or `759-761`."""
    first, last = lines
    return str(first) if first == last else f"{first}-{last}"


def minute_written(moment: datetime) -> str:
    """A moment to the minute, in UTC: `2026-11-28 09:50 UTC`."""
    return moment.astimezone(UTC).strftime("%Y-%m-%d %H:%M UTC")
