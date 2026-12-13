"""The models of OpenAI, through the library of the provider."""

import threading

import openai
from openai.types.chat import (
    ChatCompletion,
    ChatCompletionAssistantMessageParam,
    ChatCompletionMessageParam,
    ChatCompletionSystemMessageParam,
    ChatCompletionUserMessageParam,
)

from ..api import (
    CompletionRequest,
    CompletionResponse,
    Message,
    Role,
)
from ..errors import ErrorKind, ProviderError
from ..finish import CHAT_COMPLETIONS, normalized
from ..replies import checked
from ..status import refusal

NAME = "openai"
# Named here so that no variable of the environment sends the text elsewhere.
SERVICE = "https://api.openai.com/v1"


class OpenAIService:
    """One request to the service of OpenAI."""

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
        try:
            # No attempt of the library: the attempts and their waits are counted
            # once, by factai.
            with openai.OpenAI(
                api_key=self._key,
                base_url=self._service,
                timeout=time_left_s,
                max_retries=0,
            ) as client:
                completion = client.chat.completions.create(
                    model=self._model,
                    messages=[_written(message) for message in request.messages],
                    max_completion_tokens=request.max_output_tokens,
                    temperature=(
                        openai.omit
                        if request.temperature is None
                        else request.temperature
                    ),
                    response_format=(
                        {"type": "json_object"} if request.json_reply else openai.omit
                    ),
                )
        except openai.APIStatusError as error:
            retry_after = error.response.headers.get("retry-after")
            said = f"{error.code} {error.message}"
            # Not chained: the error of the service may repeat the prompt.
            raise refusal(error.status_code, said, retry_after) from None
        except openai.APITimeoutError:
            raise ProviderError(ErrorKind.TIMEOUT) from None
        except (openai.APIError, ValueError):
            # A connection that failed or broke, or an answer that is not a reply:
            # the library lets through the error of a body that is not JSON.
            raise ProviderError(ErrorKind.TRANSIENT) from None
        return _completion(completion)


def _written(message: Message) -> ChatCompletionMessageParam:
    if message.role is Role.SYSTEM:
        return ChatCompletionSystemMessageParam(role="system", content=message.content)
    if message.role is Role.USER:
        return ChatCompletionUserMessageParam(role="user", content=message.content)
    return ChatCompletionAssistantMessageParam(
        role="assistant", content=message.content
    )


def _completion(completion: ChatCompletion) -> CompletionResponse:
    # The library does not check what the service sent: a field may be missing.
    try:
        choice = completion.choices[0]
        # Adding to a text fails for anything that is not one.
        text = (choice.message.content or "") + ""
        reason, said = normalized(choice.finish_reason, CHAT_COMPLETIONS)
        usage = completion.usage
        input_tokens = usage.prompt_tokens + 0 if usage is not None else None
        output_tokens = usage.completion_tokens + 0 if usage is not None else None
    except (AttributeError, TypeError, IndexError):
        raise ProviderError(ErrorKind.TRANSIENT) from None
    return CompletionResponse(
        text=checked(text),
        finish_reason=reason,
        provider_finish_reason=said,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
    )
