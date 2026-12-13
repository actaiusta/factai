"""What is recorded of an observation."""

from dataclasses import dataclass
from datetime import datetime
from enum import Enum

from factai.corpus import Replacement
from factai.providers import ErrorKind, FinishReason

from ..identity import Identity
from ..outcome import Cause, Status

FULL = "full"
RESERVED = "reserved"
CORRECTION_DOES_NOT_FIT = "correction_does_not_fit"


class Phase(Enum):
    """The part of an observation a step belongs to."""

    SELECTION = "selection"
    READING = "reading"
    RESPONSE = "response"


class Outcome(Enum):
    """What became of a starting point."""

    READ = "read"
    # Its text is in the text of a starting point already read.
    CONTAINED = "contained"
    EXCLUDED = "excluded"
    UNAVAILABLE = "unavailable"
    NOT_READ_BUDGET = "not_read_budget"


@dataclass(frozen=True)
class Step:
    """A starting point, settled in the selection or tried in the reading."""

    phase: Phase
    start: str
    outcome: Outcome
    # Why it is excluded or unavailable.
    reason: str | None = None
    # The key of the unit read that contains it.
    via: str | None = None
    # The estimated size of its reading, in tokens.
    size: int | None = None
    # Its number among the readings that were sent.
    reading: int | None = None


@dataclass(frozen=True)
class ReadingRecord:
    """A unit sent to the model, with what tells later whether it is still the same."""

    number: int
    key: str
    document: str
    bytes_fingerprint: str
    # Of the document with its reserved text hidden, and of its units.
    document_fingerprint: str
    producer: str
    rules_fingerprint: str
    # Counted in the text of the document with its reserved text hidden.
    interval: tuple[int, int]
    # Line ends the document has after the first placeholder and the text has not:
    # with them a character of the text is found again in the document.
    dropped_after_first: int
    lines: tuple[int, int]
    fingerprint: str
    # What was replaced in the text and where it is in the file: it stays in the archive.
    replaced: tuple[Replacement, ...]


class PartKind(Enum):
    """What a text sent to the model is."""

    CONTRACT = "contract"
    LENS = "lens"
    INPUT = "input"
    READING = "reading"
    REPLY = "reply"
    CORRECTION = "correction"


@dataclass(frozen=True)
class Part:
    """A text of a request, named by its fingerprint, in the message it belongs to."""

    message: str
    kind: PartKind
    fingerprint: str


@dataclass(frozen=True)
class Request:
    """One request to the model and what came back."""

    parts: tuple[Part, ...]
    provider: str
    model: str
    temperature: str | None
    max_output_tokens: int
    # The size of what was sent, as factai estimates it.
    estimated_tokens: int
    # As the provider counts them; None when it does not say.
    input_tokens: int | None
    output_tokens: int | None
    duration_ms: int
    finish_reason: FinishReason | None
    provider_finish_reason: str | None
    # The fingerprint of the reply, kept whole; None when there was none.
    response: str | None
    # Why the request gave nothing to read.
    error: ErrorKind | None = None


class Source(Enum):
    """Where a number of tokens comes from."""

    PROVIDER = "provider"
    ESTIMATE = "estimate"
    SETTINGS = "settings"


@dataclass(frozen=True)
class Term:
    name: str
    tokens: int
    source: Source


@dataclass(frozen=True)
class CorrectionNotSent:
    """A request of correction that would not fit the context, with the numbers that say so."""

    terms: tuple[Term, ...]
    reason: str = CORRECTION_DOES_NOT_FIT


class CoverageOutcome(Enum):
    """What an observation says of a unit of the state."""

    READ = "read"
    NOT_READ_BUDGET = "not_read_budget"
    UNAVAILABLE = "unavailable"
    EXCLUDED = "excluded"
    # Not kept: it is every unit of the state that has no other outcome.
    NEVER_SHOWN = "never_shown"
    # Not produced yet: listed so that whoever lists the outcomes already knows them.
    MAPPED = "mapped"
    OUTSIDE_SCOPE = "outside_scope"


@dataclass(frozen=True)
class Covered:
    key: str
    outcome: CoverageOutcome
    reason: str | None = None
    representation: str | None = None
    # The key of the unit read whose text holds this one.
    via: str | None = None
    # Whether its text held a placeholder.
    placeholders: bool | None = None


@dataclass(frozen=True)
class Record:
    """Everything an observation did, in the order it did it."""

    steps: tuple[Step, ...]
    readings: tuple[ReadingRecord, ...]
    requests: tuple[Request, ...]
    not_sent: CorrectionNotSent | None
    # In the order of the keys.
    coverage: tuple[Covered, ...]


@dataclass(frozen=True)
class Observation:
    """An observation as the archive keeps it."""

    id: str
    run: int
    identity: Identity
    # The fingerprint of how the state was read: the same commit may be read otherwise later.
    state_structure: str
    status: Status
    cause: Cause | None
    created_at: datetime
    factai_version: str
    record: Record
