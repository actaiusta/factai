"""The file of a lens: a header that says what the lens is, then the text for the model."""

import hashlib
from dataclasses import dataclass

import rfc8785

from .errors import LensError, LensProblem
from .header import read_header

_OPENING = "---\n"
_CLOSING = "\n---\n"


@dataclass(frozen=True)
class Lens:
    """A kind of observation: what the model is told to look for."""

    format: int
    name: str
    version: str
    description: str
    input: str
    # Put in the prompt as it is written. It is never read as a template: a body
    # that names a file must not have the file read.
    body: str
    fingerprint: str


def read_lens(content: bytes) -> Lens:
    """Read the file of a lens; raise LensError, without its text, if it is not one."""
    try:
        text = content.decode("utf-8")
    except UnicodeDecodeError:
        # Not chained: the decoding error holds the bytes it could not decode.
        raise LensError(LensProblem.NOT_UTF8) from None
    header_text, body = _parts(text)
    header = read_header(header_text)
    # The header counts as what it says, the body as it is written.
    described = rfc8785.dumps(header.model_dump())
    fingerprint = hashlib.sha256(described + body.encode("utf-8")).hexdigest()
    return Lens(
        format=header.format,
        name=header.name,
        version=header.version,
        description=header.description,
        input=header.input,
        body=body,
        fingerprint=fingerprint,
    )


def _parts(text: str) -> tuple[str, str]:
    """Return the header and the body: the header ends at the first line that closes it."""
    if not text.startswith(_OPENING):
        raise LensError(LensProblem.NO_HEADER)
    # The line end of the opening line may be the one before the closing line.
    closing = text.find(_CLOSING, len(_OPENING) - 1)
    if closing < 0:
        if text.endswith(_CLOSING.rstrip("\n")):
            raise LensError(LensProblem.EMPTY_BODY)
        raise LensError(LensProblem.NO_HEADER)
    body = text[closing + len(_CLOSING) :]
    if not body:
        raise LensError(LensProblem.EMPTY_BODY)
    return text[len(_OPENING) : closing + 1], body
