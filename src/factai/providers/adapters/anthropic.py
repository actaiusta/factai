"""The models of Anthropic, through the library of the provider."""

import threading

import anthropic
from anthropic.types import (
    AssistantMessageParam,
    Message,
    MessageParam,
    UserMessageParam,
)

from .. import api
from ..api import CompletionRequest, CompletionResponse, Role
from ..errors import ErrorKind, ProviderError
from ..finish import ANTHROPIC, normalized
from ..replies import checked
from ..status import refusal

NAME = "anthropic"
# Named here so that no variable of the environment sends the text elsewhere.
SERVICE = "https://api.anthropic.com"


class AnthropicService:
    """One request to the service of Anthropic."""

    def __init__(self, model: str, key: str, *, service: str = SERVICE) -> None:
        self._model = model
        self._key = key
        self._service = service

    def __call__(
        self,
        request: CompletionRequest,
        time_left_s: float,
        left_behind: threading.Event,
    ) -> CompletionResponse:
        if request.temperature is not None:
            # The service refuses a request that carries a temperature, even its
            # default one: it is refused here, as the service would, and not sent.
            raise ProviderError(ErrorKind.INVALID_REQUEST)
        system = "\n\n".join(
            message.content
            for message in request.messages
            if message.role is Role.SYSTEM
        )
        turns = [
            _written(message)
            for message in request.messages
            if message.role is not Role.SYSTEM
        ]
        try:
            # No attempt of the library: the attempts and their waits are counted
            # once, by factai. No tracing: only the provider receives the text.
            with anthropic.Anthropic(
                api_key=self._key,
                base_url=self._service,
                timeout=time_left_s,
                max_retries=0,
                open_telemetry=False,
            ) as client:
                message = client.messages.create(
                    model=self._model,
                    max_tokens=request.max_output_tokens,
                    system=system or anthropic.omit,
                    messages=turns,
                )
        except anthropic.APIStatusError as error:
            retry_after = error.response.headers.get("retry-after")
            # Not chained: the error of the service may repeat the prompt.
            raise refusal(error.status_code, error.message, retry_after) from None
        except anthropic.APITimeoutError:
            raise ProviderError(ErrorKind.TIMEOUT) from None
        except (anthropic.APIError, ValueError):
            # A connection that failed or broke, or an answer that is not a reply:
            # the library lets through the error of a body that is not JSON.
            raise ProviderError(ErrorKind.TRANSIENT) from None
        return _completion(message)


def _written(message: api.Message) -> MessageParam:
    if message.role is Role.USER:
        return UserMessageParam(role="user", content=message.content)
    return AssistantMessageParam(role="assistant", content=message.content)


def _completion(message: Message) -> CompletionResponse:
    # The library does not check what the service sent: a field may be missing.
    try:
        text = "".join(block.text for block in message.content if block.type == "text")
        reason, said = normalized(message.stop_reason, ANTHROPIC)
        usage = message.usage
        input_tokens = (
            usage.input_tokens
            + (usage.cache_creation_input_tokens or 0)
            + (usage.cache_read_input_tokens or 0)
        )
        output_tokens = usage.output_tokens + 0
    except (AttributeError, TypeError):
        raise ProviderError(ErrorKind.TRANSIENT) from None
    return CompletionResponse(
        text=checked(text),
        finish_reason=reason,
        provider_finish_reason=said,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
    )
