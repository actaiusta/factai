"""The reason a reply ended, from the value of each provider to the four of factai."""

from collections.abc import Mapping

from .api import FinishReason

ANTHROPIC: Mapping[str, FinishReason] = {
    "end_turn": FinishReason.STOP,
    "stop_sequence": FinishReason.STOP,
    "max_tokens": FinishReason.OUTPUT_LIMIT,
    "model_context_window_exceeded": FinishReason.CONTEXT_LIMIT,
}

# Any other value, safety and recitation among them, is not a cut.
GEMINI: Mapping[str, FinishReason] = {
    "STOP": FinishReason.STOP,
    "MAX_TOKENS": FinishReason.OUTPUT_LIMIT,
}

# The values of the `chat/completions` interface, of OpenAI and of compatible services.
CHAT_COMPLETIONS: Mapping[str, FinishReason] = {
    "stop": FinishReason.STOP,
    "length": FinishReason.OUTPUT_LIMIT,
}


def normalized(
    value: object, known: Mapping[str, FinishReason]
) -> tuple[FinishReason, str | None]:
    """Return the reason factai acts on, and the value of the provider if it is text.

    A value that is missing or unknown is not a cut: only a declared limit is.
    """
    if not isinstance(value, str):
        return FinishReason.OTHER, None
    return known.get(value, FinishReason.OTHER), value
