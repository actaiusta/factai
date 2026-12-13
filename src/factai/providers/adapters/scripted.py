"""Replies written beforehand, in a file or in a recording: for tests and for re-running."""

import json
from collections.abc import Iterable

from ..api import CompletionRequest, CompletionResponse, FinishReason
from ..errors import ErrorKind, ProviderError
from ..replies import checked

NAME = "scripted"


class ScriptEnded(LookupError):
    """A request was made after the last reply of the script."""


class ScriptedProvider:
    """A provider that gives the replies of a script, in their order, and no other."""

    name = NAME

    def __init__(self, replies: Iterable[CompletionResponse | ProviderError]) -> None:
        self._replies = iter(replies)
        self._requests: list[CompletionRequest] = []

    @property
    def requests(self) -> tuple[CompletionRequest, ...]:
        """The requests received so far."""
        return tuple(self._requests)

    def complete(self, request: CompletionRequest) -> CompletionResponse:
        self._requests.append(request)
        try:
            reply = next(self._replies)
        except StopIteration:
            raise ScriptEnded from None
        if isinstance(reply, ProviderError):
            raise reply
        # The same checks as for a service: what reads the reply relies on them.
        checked(reply.text)
        return reply


def scripted_from_json(content: str) -> ScriptedProvider:
    """Read a script: a list of replies, each `{"text": …}` or `{"error": …}`.

    A reply may give its `finish_reason`, one of the four values, and the counts
    `input_tokens` and `output_tokens`; without a reason, the model stopped by itself.
    Raises ValueError, without the content, if it is not a script.
    """
    try:
        written = json.loads(content)
        if not isinstance(written, list):
            raise TypeError
        return ScriptedProvider([_reply(entry) for entry in written])
    except (ValueError, TypeError, KeyError, RecursionError):
        raise ValueError("not a script of replies") from None


def _reply(entry: dict[str, object]) -> CompletionResponse | ProviderError:
    if "error" in entry:
        return ProviderError(ErrorKind(entry["error"]))
    text = entry["text"]
    if not isinstance(text, str):
        raise TypeError
    said = entry.get("provider_finish_reason")
    return CompletionResponse(
        text=text,
        finish_reason=FinishReason(entry.get("finish_reason", FinishReason.STOP.value)),
        provider_finish_reason=said if isinstance(said, str) else None,
        input_tokens=_count(entry.get("input_tokens")),
        output_tokens=_count(entry.get("output_tokens")),
    )


def _count(value: object) -> int | None:
    if value is None:
        return None
    if type(value) is not int or value < 0:
        raise TypeError
    return value
