"""The header of a lens: the keys it must hold, each with the values it admits."""

import re
from typing import Annotated, Literal

import yaml
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, ValidationError

from .errors import LensError, LensProblem


def _written_as(pattern: str) -> AfterValidator:
    form = re.compile(pattern)

    def check(text: str) -> str:
        if form.fullmatch(text) is None:
            raise ValueError("not written in the admitted form")
        return text

    return AfterValidator(check)


_NUMBER = r"(?:0|[1-9][0-9]*)"


class Header(BaseModel):
    """What a lens says of itself. Every key is required, and no other is admitted."""

    # Strict: `1.0` is not a version. Errors hide their input: an error about a lens
    # carries no text of its file.
    model_config = ConfigDict(
        extra="forbid", frozen=True, strict=True, hide_input_in_errors=True
    )

    # A whole number, not a literal: `true` and `1.0` are equal to 1 and are not 1.
    format: Annotated[int, Field(ge=1, le=1)]
    name: Annotated[str, _written_as(r"[a-z][a-z0-9-]{1,39}")]
    version: Annotated[str, _written_as(rf"{_NUMBER}\.{_NUMBER}\.{_NUMBER}")]
    description: Annotated[str, Field(max_length=300)]
    input: Literal["question"]


def read_header(text: str) -> Header:
    """Read the header of a lens; raise LensError if it is not one."""
    try:
        # The safe loader builds only mappings, lists and scalars: a tag that names
        # a Python object is an error, not a call.
        written = yaml.safe_load(text)
    except (yaml.YAMLError, ValueError, RecursionError):
        # Not chained: the reader quotes the line it stopped at.
        raise LensError(LensProblem.UNREADABLE_HEADER) from None
    if not isinstance(written, dict):
        raise LensError(LensProblem.UNREADABLE_HEADER)
    try:
        return Header.model_validate(written)
    except ValidationError as error:
        raise LensError(LensProblem.WRONG_HEADER, _key_at_fault(error)) from None


def _key_at_fault(error: ValidationError) -> str | None:
    first = error.errors(include_url=False, include_context=False, include_input=False)[
        0
    ]
    key = first["loc"][0] if first["loc"] else None
    # A key the format does not know is text of the file: it is not repeated.
    return key if key in Header.model_fields else None
