"""The contract of a model provider: what factai asks, and what it gets back."""

from dataclasses import dataclass
from enum import Enum
from typing import Protocol

# The most factai reads of a reply. The limit on the output is a request, which a
# faulty or hostile service may ignore: a reply of gigabytes would fill the memory.
MAX_REPLY_BYTES = 256 * 1024


class Role(Enum):
    """Who a message of a request is from."""

    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"


@dataclass(frozen=True)
class Message:
    role: Role
    content: str


@dataclass(frozen=True)
class CompletionRequest:
    """One request to a model."""

    messages: tuple[Message, ...]
    max_output_tokens: int
    # None: none is asked, and the service samples as it does by itself.
    temperature: float | None
    # Asks for the JSON mode of the provider, where it has one.
    json_reply: bool = False


class FinishReason(Enum):
    """Why the service stopped writing the reply, in the four values factai acts on."""

    # The model ended the reply itself: the text is whole.
    STOP = "stop"
    # The service cut the reply at the limit on the output: the text is cut.
    OUTPUT_LIMIT = "output_limit"
    # The service cut the reply because prompt and reply filled the context.
    CONTEXT_LIMIT = "context_limit"
    # Any other reason, or none given: factai does not know whether the text is whole.
    OTHER = "other"


@dataclass(frozen=True)
class CompletionResponse:
    """The reply of a model to one request."""

    text: str
    finish_reason: FinishReason
    # The reason as the provider gave it, kept for whoever looks into a reply.
    provider_finish_reason: str | None = None
    # As the provider counts them; None when it does not say.
    input_tokens: int | None = None
    output_tokens: int | None = None


class Provider(Protocol):
    """A model that answers requests."""

    @property
    def name(self) -> str: ...

    def complete(self, request: CompletionRequest) -> CompletionResponse:
        """Return the reply of the model; raise ProviderError when there is none."""
        ...
