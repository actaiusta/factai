"""The formats included, and which one a document is written in."""

from ..api import Format
from .markdown import MARKDOWN
from .python import PYTHON
from .text import TEXT

# A new format is a module of this package and an entry here.
FORMATS: tuple[Format, ...] = (PYTHON, MARKDOWN, TEXT)

_INTERPRETER_LINE = "#!"


def format_of(path: str, first_line: str) -> Format:
    """Return the format of a document: by the ending of its name, else by its first line."""
    name = path.rsplit("/", 1)[-1]
    dot = name.rfind(".")
    # A name that only starts with a dot, like `.profile`, has no ending.
    ending = name[dot:].lower() if dot > 0 else ""
    for one in FORMATS:
        if ending in one.extensions:
            return one
    if first_line.startswith(_INTERPRETER_LINE):
        for one in FORMATS:
            if any(word in first_line for word in one.interpreters):
                return one
    return TEXT
