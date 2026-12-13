"""Which files of a state are documents, and which documents are read."""

import re
from dataclasses import dataclass

from factai.packs import imitates_prompt_delimiter

from .model import Exclusion, NotDocument
from .working import Content, Found

_BYTE_ORDER_MARK = "\ufeff"
# A line end would add lines to a prompt, which writes the path in lines of its own.
_NOT_IN_A_LINE = re.compile("[\x00-\x1f\x7f-\x9f\u2028\u2029]")
_NAME_SEPARATOR = "::"
_RULES_FOLDER = ".factai/"
_NOT_FOR_READING = (".svg", ".min.js", ".min.css", ".map")
_LOCKFILES = frozenset(
    {
        "poetry.lock",
        "uv.lock",
        "Pipfile.lock",
        "package-lock.json",
        "yarn.lock",
        "pnpm-lock.yaml",
        "Cargo.lock",
        "composer.lock",
        "Gemfile.lock",
    }
)


@dataclass(frozen=True)
class Excluded:
    """A document that is neither analysed nor read."""

    path: str
    bytes_fingerprint: str
    exclusion: Exclusion


@dataclass(frozen=True)
class Text:
    """A document that is read, with its text."""

    path: str
    bytes_fingerprint: str
    text: str


Verdict = NotDocument | Excluded | Text


def key_path(path: bytes) -> str | None:
    """Return the path as it is written in a key, or None if a key cannot hold it."""
    try:
        written = path.decode("utf-8")
    except UnicodeDecodeError:
        return None
    if (
        _NAME_SEPARATOR in written
        or _NOT_IN_A_LINE.search(written)
        or imitates_prompt_delimiter(written)
    ):
        return None
    return written


def judge(path: bytes, found: Found) -> Verdict:
    """Say what a file is; the rules are tried in a fixed order and the first one holds."""
    if not isinstance(found, Content):
        return NotDocument.NOT_REGULAR
    written = key_path(path)
    if written is None:
        return NotDocument.UNSUPPORTED_PATH
    if b"\0" in found.head:
        return NotDocument.BINARY
    # Measured before decoding: decoding a huge file costs memory.
    if found.data is None:
        return Excluded(written, found.fingerprint, Exclusion.TOO_LARGE)
    try:
        text = found.data.decode("utf-8")
    except UnicodeDecodeError:
        return NotDocument.BINARY
    name = written.rsplit("/", 1)[-1]
    if written.startswith(_RULES_FOLDER):
        return Excluded(written, found.fingerprint, Exclusion.FACTAI_RULES)
    if name.endswith(_NOT_FOR_READING):
        return Excluded(written, found.fingerprint, Exclusion.NOT_FOR_READING)
    if name in _LOCKFILES:
        return Excluded(written, found.fingerprint, Exclusion.LOCKFILE)
    # A byte order mark is not part of the text.
    return Text(written, found.fingerprint, text.removeprefix(_BYTE_ORDER_MARK))
