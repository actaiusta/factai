"""The models of Gemini, through the library of Google."""

import math
import threading
from collections.abc import Mapping

import httpx2
from google import genai
from google.genai import errors, types
from google.genai.client import DebugConfig

from ..api import CompletionRequest, CompletionResponse, Message, Role
from ..errors import ErrorKind, ProviderError
from ..finish import GEMINI, normalized
from ..replies import checked
from ..status import refusal

NAME = "gemini"
# Named here, with the version, so that no variable of the environment chooses them.
SERVICE = "https://generativelanguage.googleapis.com"
API_VERSION = "v1"
# The reason the service gives, with the status 400, for a key that is not valid.
_KEY_REFUSED = "API_KEY_INVALID"


class GeminiService:
    """One request to the Gemini interface of Google."""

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
        system = "\n\n".join(
            message.content
            for message in request.messages
            if message.role is Role.SYSTEM
        )
        config = types.GenerateContentConfig(
            system_instruction=system or None,
            max_output_tokens=request.max_output_tokens,
            temperature=request.temperature,
            response_mime_type="application/json" if request.json_reply else None,
        )
        turns = [
            _written(message)
            for message in request.messages
            if message.role is not Role.SYSTEM
        ]
        try:
            # Followed, a redirect would carry the text and the key to another host.
            with httpx2.Client(follow_redirects=False, timeout=time_left_s) as http:
                client = genai.Client(
                    api_key=self._key,
                    vertexai=False,
                    http_options=_options(self._service, time_left_s, http),
                    # Else the environment can turn on a client that writes every
                    # request and reply to files and prints on the terminal.
                    debug_config=DebugConfig(
                        client_mode=None, replays_directory=None, replay_id=None
                    ),
                )
                reply = client.models.generate_content(
                    model=self._model, contents=turns, config=config
                )
        except errors.APIError as error:
            raise _refused(error) from None
        except httpx2.TimeoutException:
            raise ProviderError(ErrorKind.TIMEOUT) from None
        except (httpx2.HTTPError, ValueError):
            # A connection that failed or broke, or an answer that is not a reply:
            # the library lets through the error of a body that is not JSON.
            raise ProviderError(ErrorKind.TRANSIENT) from None
        return _completion(reply)


def _options(
    service: str, time_left_s: float, http: httpx2.Client
) -> types.HttpOptions:
    return types.HttpOptions(
        base_url=service,
        api_version=API_VERSION,
        # Whole milliseconds, never fewer than the time that is left.
        timeout=math.ceil(time_left_s * 1000),
        # No attempt of the library: the attempts and their waits are counted once,
        # by factai.
        retry_options=types.HttpRetryOptions(attempts=1),
        httpx_client=http,
    )


def _written(message: Message) -> types.Content:
    role = "user" if message.role is Role.USER else "model"
    return types.Content(role=role, parts=[types.Part(text=message.content)])


def _refused(error: errors.APIError) -> ProviderError:
    headers = getattr(error.response, "headers", None)
    retry_after = headers.get("retry-after") if headers is not None else None
    refused = refusal(error.code, error.message or "", retry_after)
    if _KEY_REFUSED in _reasons(error.details):
        return ProviderError(
            ErrorKind.AUTH, status=refused.status, retry_after_s=refused.retry_after_s
        )
    return refused


def _reasons(said: object) -> frozenset[str]:
    """Return the reasons the error of the service gives in its details."""
    error = said.get("error") if isinstance(said, Mapping) else None
    details = error.get("details") if isinstance(error, Mapping) else None
    if not isinstance(details, list):
        return frozenset()
    return frozenset(
        detail["reason"]
        for detail in details
        if isinstance(detail, Mapping) and isinstance(detail.get("reason"), str)
    )


def _completion(reply: types.GenerateContentResponse) -> CompletionResponse:
    usage = reply.usage_metadata
    input_tokens = usage.prompt_token_count if usage is not None else None
    # The reasoning counts in the limit of the output, so it counts in its tokens.
    output_tokens = (
        (usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0)
        if usage is not None
        else None
    )
    if not reply.candidates:
        if reply.prompt_feedback is None:
            # Neither a reply nor a refusal of the prompt: not an answer of the service.
            raise ProviderError(ErrorKind.TRANSIENT)
        # The service refused the prompt and wrote no reply: nothing to read.
        return CompletionResponse(
            text="",
            finish_reason=normalized(None, GEMINI)[0],
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )
    candidate = reply.candidates[0]
    if candidate.content is None and candidate.finish_reason is None:
        # The library reads a candidate out of anything: one with neither text nor
        # reason is not an answer of the service.
        raise ProviderError(ErrorKind.TRANSIENT)
    parts = candidate.content.parts if candidate.content is not None else None
    text = "".join(
        part.text for part in parts or () if part.text is not None and not part.thought
    )
    said = candidate.finish_reason
    reason, provider_reason = normalized(
        said.value if isinstance(said, types.FinishReason) else said, GEMINI
    )
    return CompletionResponse(
        text=checked(text),
        finish_reason=reason,
        provider_finish_reason=provider_reason,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
    )
