"""The JSON envelope every command of factai writes, and how it is written."""

import json
from typing import Any, Literal

from pydantic import Field, JsonValue

from factai.corpus import State

from .fields import Fields
from .status import StatusData

SCHEMA: Literal["factai/1"] = "factai/1"


class StateFields(Fields):
    id: str
    revision: str
    # The fingerprint of the changes not committed, or null.
    uncommitted: str | None

    @classmethod
    def of(cls, state: State) -> "StateFields":
        return cls(id=state.id, revision=state.revision, uncommitted=state.uncommitted)


class StatusFields(Fields):
    code: Literal["complete", "degraded", "interrupted"] = "complete"
    cause: str | None = None


class Envelope(Fields):
    """The same fields for every command: one that a command does not fill is null or empty."""

    # Named `schema` in the JSON: the name is taken on a model.
    schema_name: Literal["factai/1"] = Field(
        default=SCHEMA, serialization_alias="schema"
    )
    command: str
    # Null for a command that does not index the state.
    state: StateFields | None
    status: StatusFields | None = StatusFields()
    observation: JsonValue = None
    findings: tuple[Any, ...] = ()
    verdict: None = None
    pending: tuple[Any, ...] = ()
    rejected: tuple[JsonValue, ...] = ()
    unreadable: tuple[Any, ...] = ()
    coverage: JsonValue = None
    absences: tuple[JsonValue, ...] = ()
    limits: tuple[JsonValue, ...] = ()
    warnings: tuple[JsonValue, ...] = ()
    data: StatusData | dict[str, Any] | None = None


def json_text(envelope: Envelope) -> str:
    """Return the envelope as JSON in printable ASCII, ended by a line break.

    Read back, every text has its characters as they are; written so, none acts on a
    terminal the JSON is shown in: in ASCII the module escapes every character outside
    space to tilde, controls and DEL included.
    """
    written = json.dumps(
        envelope.model_dump(mode="json", by_alias=True), ensure_ascii=True, indent=2
    )
    return written + "\n"
