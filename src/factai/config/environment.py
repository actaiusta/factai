"""The keys of the model set for one command with variables of the environment."""

import re
from collections.abc import Callable, Mapping

from .errors import ConfigProblem, ConfigurationError, Source, shown_key
from .schema import ModelKeys, model_keys

PREFIX = "FACTAI_MODEL_"

# Digits only. A looser reading sets what the user did not write: the usual
# conversion from text takes `8192.0` and `+5` as integers and `0_1.5` as 1.5.
_WHOLE_NUMBER = re.compile(r"[0-9]{1,18}")
_DECIMAL_NUMBER = re.compile(r"[0-9]{1,9}(?:\.[0-9]{1,9})?")


def _whole_number(text: str) -> object:
    # A text that is not a number stays text, and is refused as a value of the key.
    return int(text) if _WHOLE_NUMBER.fullmatch(text) else text


def _decimal_number(text: str) -> object:
    return float(text) if _DECIMAL_NUMBER.fullmatch(text) else text


def _names(text: str) -> object:
    return text.split(",")


# How the text of a variable becomes a value of the type its key has in the file.
FROM_TEXT: Mapping[str, Callable[[str], object]] = {
    "provider": str,
    "name": str,
    "context_tokens": _whole_number,
    "max_output_tokens": _whole_number,
    "temperature": _decimal_number,
    "key_env": str,
    "base_url": str,
    "http_hosts": _names,
    "timeout_s": _whole_number,
}
_KEY_OF = {PREFIX + key.upper(): key for key in FROM_TEXT}


def read(environment: Mapping[str, str]) -> ModelKeys:
    """Return the keys of the model the environment sets; an empty variable sets none."""
    values: dict[str, object] = {}
    for variable in sorted(environment):
        text = environment[variable]
        if not variable.startswith(PREFIX) or text == "":
            continue
        if variable not in _KEY_OF:
            raise ConfigurationError(
                ConfigProblem.UNKNOWN_KEY,
                key=shown_key((variable,)),
                source=Source.ENVIRONMENT,
            )
        key = _KEY_OF[variable]
        values[key] = FROM_TEXT[key](text)
    return model_keys(values, Source.ENVIRONMENT)
