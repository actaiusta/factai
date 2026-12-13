"""How an observation ended."""

from enum import Enum


class Status(Enum):
    COMPLETE = "complete"
    # Something was read and answered, but not all of what a whole observation gives.
    DEGRADED = "degraded"
    # The observation stopped before a reply of the model could be read.
    INTERRUPTED = "interrupted"


class Cause(Enum):
    """Why an observation is not complete."""

    MALFORMED_RESPONSE = "malformed_response"
    TRUNCATED = "truncated"
    NOTHING_TO_READ = "nothing_to_read"
    BUDGET = "budget"
    PROVIDER_ERROR = "provider_error"
