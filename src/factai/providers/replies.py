"""The text of a reply, checked once it is read: factai keeps it and reads it as it is."""

from .api import MAX_REPLY_BYTES
from .errors import ErrorKind, ProviderError


def checked(text: str) -> str:
    """Return the text of a reply; raise ProviderError if factai cannot keep it."""
    try:
        size = len(text.encode("utf-8"))
    except UnicodeEncodeError:
        # Half of a surrogate pair, written as an escape by a faulty service: not a
        # text. Not chained: the encoding error holds the text of the reply.
        raise ProviderError(ErrorKind.TRANSIENT) from None
    if size > MAX_REPLY_BYTES:
        raise ProviderError(ErrorKind.RESPONSE_TOO_LARGE)
    return text
