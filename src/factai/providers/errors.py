"""Errors of a model provider."""

from enum import Enum


class ErrorKind(Enum):
    """Why a request to a model has no reply."""

    # The key is missing or the provider refuses it.
    AUTH = "auth"
    # The provider refuses the request: a model that does not exist, a parameter.
    INVALID_REQUEST = "invalid_request"
    RATE_LIMIT = "rate_limit"
    # An error of the service, or a connection that fails or breaks.
    TRANSIENT = "transient"
    # The provider refuses the prompt because it does not fit the context.
    CONTEXT_OVERFLOW = "context_overflow"
    # The time given to the request, new attempts included, is over.
    TIMEOUT = "timeout"
    RESPONSE_TOO_LARGE = "response_too_large"


class ProviderError(Exception):
    """A request to a model has no reply.

    It carries no text of the request or of the service: a service may repeat
    the prompt in its error.
    """

    def __init__(
        self,
        kind: ErrorKind,
        *,
        status: int | None = None,
        retry_after_s: float | None = None,
        key_variable: str | None = None,
    ) -> None:
        super().__init__(kind, status, retry_after_s, key_variable)
        self.kind = kind
        # The HTTP status of the service, when it answered.
        self.status = status
        # How long the provider asks to wait before a new attempt.
        self.retry_after_s = retry_after_s
        # The environment variable the key was looked for in, when it is missing.
        self.key_variable = key_variable


class AdapterNotInstalled(Exception):
    """The adapter needs a library that comes with an extra of factai."""

    def __init__(self, extra: str) -> None:
        super().__init__(extra)
        self.extra = extra
