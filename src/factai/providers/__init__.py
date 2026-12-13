"""The model providers: one contract, an adapter for each, and the new attempts."""

from .adapters.scripted import ScriptedProvider, ScriptEnded, scripted_from_json
from .api import (
    MAX_REPLY_BYTES,
    CompletionRequest,
    CompletionResponse,
    FinishReason,
    Message,
    Provider,
    Role,
)
from .errors import AdapterNotInstalled, ErrorKind, ProviderError
from .selection import key_variable, provider_for

__all__ = [
    "MAX_REPLY_BYTES",
    "AdapterNotInstalled",
    "CompletionRequest",
    "CompletionResponse",
    "ErrorKind",
    "FinishReason",
    "Message",
    "Provider",
    "ProviderError",
    "Role",
    "ScriptEnded",
    "ScriptedProvider",
    "key_variable",
    "provider_for",
    "scripted_from_json",
]
