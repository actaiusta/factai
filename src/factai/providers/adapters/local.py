"""Any service that speaks the `chat/completions` interface, at an address the user chose."""

import json
import threading

from factai.config import ServiceAddress

from .. import transport
from ..api import (
    CompletionRequest,
    CompletionResponse,
)
from ..errors import ErrorKind, ProviderError
from ..finish import CHAT_COMPLETIONS, normalized
from ..replies import checked
from ..status import refusal

NAME = "local"


class LocalService:
    """One request to the service, with the standard library alone."""

    def __init__(self, address: ServiceAddress, model: str, key: str | None) -> None:
        self._url = f"{address.url.rstrip('/')}/chat/completions"
        # A request to this machine never goes through a proxy named in the environment.
        self._direct = address.loopback
        self._model = model
        self._key = key

    def __call__(
        self,
        request: CompletionRequest,
        time_left_s: float,
        left_behind: threading.Event,
    ) -> CompletionResponse:
        answer = transport.post(
            self._url,
            self._headers(),
            json.dumps(self._asked(request)).encode("utf-8"),
            time_left_s=time_left_s,
            left_behind=left_behind,
            direct=self._direct,
        )
        if not answer.is_reply:
            said = answer.body.decode("utf-8", errors="replace")
            raise refusal(answer.status, said, answer.retry_after)
        if answer.is_too_large:
            raise ProviderError(ErrorKind.RESPONSE_TOO_LARGE)
        return _completion(answer.body)

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self._key is not None:
            headers["Authorization"] = f"Bearer {self._key}"
        return headers

    def _asked(self, request: CompletionRequest) -> dict[str, object]:
        asked: dict[str, object] = {
            "model": self._model,
            "messages": [
                {"role": message.role.value, "content": message.content}
                for message in request.messages
            ],
            "max_tokens": request.max_output_tokens,
            "stream": False,
        }
        if request.temperature is not None:
            asked["temperature"] = request.temperature
        if request.json_reply:
            asked["response_format"] = {"type": "json_object"}
        return asked


def _completion(body: bytes) -> CompletionResponse:
    """Read the reply of the service; one that is not a completion is a failed request."""
    try:
        completion = json.loads(body)
        choice = completion["choices"][0]
        text = choice["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError, RecursionError):
        # ValueError: bytes that are not JSON. RecursionError: brackets nested too deep.
        raise ProviderError(ErrorKind.TRANSIENT) from None
    if text is None:
        text = ""
    if not isinstance(text, str):
        raise ProviderError(ErrorKind.TRANSIENT)
    reason, said = normalized(choice.get("finish_reason"), CHAT_COMPLETIONS)
    usage = completion.get("usage")
    counts = usage if isinstance(usage, dict) else {}
    return CompletionResponse(
        text=checked(text),
        finish_reason=reason,
        provider_finish_reason=said,
        input_tokens=_count(counts.get("prompt_tokens")),
        output_tokens=_count(counts.get("completion_tokens")),
    )


def _count(value: object) -> int | None:
    # `True` is an integer for Python and is not a count.
    return value if type(value) is int and value >= 0 else None
