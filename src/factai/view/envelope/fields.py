"""The base of every JSON object of the envelope."""

from pydantic import BaseModel, ConfigDict


class Fields(BaseModel):
    """A JSON object: its fields are fixed, and do not change once it is made."""

    model_config = ConfigDict(frozen=True, extra="forbid")
