"""The keys the user may write, each with the values it admits."""

import re
from collections.abc import Mapping
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    PlainValidator,
    ValidationError,
)

from .address import ServiceAddress, service_address, written_host
from .errors import ConfigProblem, ConfigurationError, Source, shown_key

# Strict: a value is never converted from another type, so `true` is not 1 token.
# Errors hide their input: a value may be a provider key written in the wrong place.
_RULES = ConfigDict(extra="forbid", frozen=True, strict=True, hide_input_in_errors=True)
_UNKNOWN = "extra_forbidden"
# A key that is not text, like `1:` or `~:` in the file.
_NOT_A_NAME = "invalid_key"


def _written_as(pattern: str) -> AfterValidator:
    form = re.compile(pattern)

    def check(text: str) -> str:
        if form.fullmatch(text) is None:
            raise ValueError("not written in the admitted form")
        return text

    return AfterValidator(check)


# Bounded here, or refused later as an internal error: a time limit of 1e10 seconds
# overflows when the request starts, an integer of 2**63 when SQLite stores it.
_Count = Annotated[int, Field(gt=0, le=2**31 - 1)]
_Temperature = Annotated[float, Field(ge=0, allow_inf_nan=False)]
# Printable ASCII: a name goes to the provider, to the archive and to the terminal.
_Name = Annotated[str, _written_as(r"[!-~](?:[ -~]{0,198}[!-~])?")]
_VariableName = Annotated[str, _written_as(r"[A-Za-z_][A-Za-z0-9_]{0,127}")]
_Address = Annotated[ServiceAddress, PlainValidator(service_address)]
_Host = Annotated[str, AfterValidator(written_host)]


class ModelKeys(BaseModel):
    """The keys of the model as one source gives them: None is a key not written."""

    model_config = _RULES

    provider: Literal["anthropic", "openai", "gemini", "local"] | None = None
    name: _Name | None = None
    context_tokens: _Count | None = None
    max_output_tokens: _Count | None = None
    temperature: _Temperature | None = None
    key_env: _VariableName | None = None
    base_url: _Address | None = None
    http_hosts: list[_Host] | None = None
    timeout_s: _Count | None = None


class FileDocument(BaseModel):
    """The configuration file."""

    model_config = _RULES

    version: int | None = None
    model: ModelKeys | None = None


def model_keys(values: Mapping[str, object], source: Source) -> ModelKeys:
    """Check the keys of the model written in one source."""
    try:
        return ModelKeys.model_validate(values)
    except ValidationError as error:
        raise refusal(error, source, under=("model",)) from None


def refusal(
    error: ValidationError, source: Source, under: tuple[str, ...] = ()
) -> ConfigurationError:
    """Say which key a source got wrong, leaving out what it holds."""
    errors = error.errors(include_url=False, include_context=False, include_input=False)
    first = errors[0]
    if first["type"] == _NOT_A_NAME:
        return ConfigurationError(ConfigProblem.UNKNOWN_KEY, source=source)
    key = shown_key((*under, *first["loc"]))
    if first["type"] == _UNKNOWN:
        return ConfigurationError(ConfigProblem.UNKNOWN_KEY, key=key, source=source)
    return ConfigurationError(ConfigProblem.WRONG_VALUE, key=key, source=source)
