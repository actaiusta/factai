"""What the refusal of a service means: which kind of error, and how long to wait."""

import re

from .errors import ErrorKind, ProviderError

_AUTH = frozenset({401, 403})
_RATE_LIMIT = 429
_FIRST_SERVICE_ERROR = 500

# How services say that the prompt does not fit the context of the model: the code
# of OpenAI, the messages of Anthropic, of Gemini, of llama.cpp and of vLLM.
_CONTEXT_OVERFLOW = (
    "context_length_exceeded",
    "maximum context length",
    "exceeds the context window",
    "prompt is too long",
    "exceeds the maximum number of tokens allowed",
    "exceed context limit",
    "exceeds the available context size",
    "exceed_context_size",
)

# Seconds, whole or decimal. A date is not read: the fixed waits apply.
_SECONDS = re.compile(r"[0-9]{1,6}(?:\.[0-9]{1,6})?")


def refusal(status: int, said: str, retry_after: str | None) -> ProviderError:
    """Return the error for an answer of a service that is not a reply."""
    return ProviderError(
        _kind(status, said), status=status, retry_after_s=_seconds(retry_after)
    )


def _kind(status: int, said: str) -> ErrorKind:
    if status in _AUTH:
        return ErrorKind.AUTH
    if status == _RATE_LIMIT:
        return ErrorKind.RATE_LIMIT
    if status >= _FIRST_SERVICE_ERROR:
        return ErrorKind.TRANSIENT
    lowered = said.lower()
    if any(words in lowered for words in _CONTEXT_OVERFLOW):
        return ErrorKind.CONTEXT_OVERFLOW
    # A redirect too: following it would send text and key to another host.
    return ErrorKind.INVALID_REQUEST


def _seconds(retry_after: str | None) -> float | None:
    if retry_after is None or _SECONDS.fullmatch(retry_after.strip()) is None:
        return None
    return float(retry_after)
