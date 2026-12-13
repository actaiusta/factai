"""The JSON document of a command of factai-dev, and how it is written."""

import json
from typing import Literal

from pydantic import Field

from factai.view.envelope.fields import Fields

SCHEMA: Literal["factai-dev/1"] = "factai-dev/1"


class Document(Fields):
    """The fields every document starts with; a command adds its own after them."""

    # Named `schema` in the JSON: the name is taken on a model.
    schema_name: Literal["factai-dev/1"] = Field(
        default=SCHEMA, serialization_alias="schema"
    )
    command: str


def json_text(document: Document) -> str:
    """Return the document as JSON in printable ASCII, ended by a line break.

    In ASCII every character outside space to tilde is escaped, so none acts on the
    terminal the JSON is shown in.
    """
    written = json.dumps(
        document.model_dump(mode="json", by_alias=True), ensure_ascii=True, indent=2
    )
    return written + "\n"
