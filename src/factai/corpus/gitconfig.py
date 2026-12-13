"""One value of a git configuration file, read without git and without guessing."""

import re

_SECTION = re.compile(r'\[\s*([A-Za-z0-9.-]+)\s*("(?:[^"\\]|\\.)*")?\s*\]')
_KEY = re.compile(r"([A-Za-z][A-Za-z0-9-]*)\s*(=?)\s*")
_ESCAPES = {"\\": "\\", '"': '"', "n": "\n", "t": "\t", "b": "\b"}
_COMMENTS = "#;"
# Sections that bring in other files: what they set cannot be known from this file.
_INCLUDES = frozenset({"include", "includeif"})


class ValueNotKnown(Exception):
    """The file is written in a way this reader does not follow."""


def core_worktree(content: bytes) -> str | None:
    """Return the `core.worktree` of a configuration file, or None if it sets none.

    Raises ValueNotKnown rather than guess: for a line it cannot read, and for a
    file that includes others.
    """
    try:
        text = content.decode("utf-8")
    except UnicodeDecodeError:
        raise ValueNotKnown from None
    section = ""
    worktree = None
    for line in _whole_lines(text):
        rest = line.strip()
        header = _SECTION.match(rest)
        if header is not None:
            if header[1].lower() in _INCLUDES:
                raise ValueNotKnown
            # With a subsection it is another section: `core.<name>.worktree`.
            section = header[1].lower() if header[2] is None else ""
            rest = rest[header.end() :].strip()
        if section != "core" or not rest or rest[0] in _COMMENTS:
            continue
        key = _KEY.match(rest)
        if key is None:
            raise ValueNotKnown
        if key[1].lower() == "worktree":
            if not key[2]:
                raise ValueNotKnown
            worktree = _value(rest[key.end() :])
    return worktree


def _whole_lines(text: str) -> list[str]:
    """Return the lines, each joined with the ones a final backslash continues it on."""
    lines: list[str] = []
    continued = ""
    for line in text.split("\n"):
        line = continued + line.removesuffix("\r")
        backslashes = len(line) - len(line.rstrip("\\"))
        if backslashes % 2:
            continued = line[:-1]
        else:
            lines.append(line)
            continued = ""
    if continued:
        lines.append(continued)
    return lines


def _value(written: str) -> str:
    """Read a value as git does: quotes group, a backslash escapes, a comment ends it."""
    value: list[str] = []
    quoted = False
    kept = 0
    position = 0
    while position < len(written):
        character = written[position]
        position += 1
        if character == "\\":
            if position == len(written) or written[position] not in _ESCAPES:
                raise ValueNotKnown
            value.append(_ESCAPES[written[position]])
            position += 1
        elif character == '"':
            quoted = not quoted
        elif character in _COMMENTS and not quoted:
            break
        else:
            value.append(character)
            if quoted or not character.isspace():
                kept = len(value)
            continue
        kept = len(value)
    if quoted:
        raise ValueNotKnown
    # Spaces at the end count only inside quotes.
    return "".join(value[:kept])
