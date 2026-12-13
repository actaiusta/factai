"""What a command shows, as the view receives it from the domain."""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from factai.corpus import ShownText, State, Unit
from factai.findings import Anchor
from factai.knowledge import (
    KnownClaim,
    KnownFinding,
    KnownObservation,
    KnownUnreadable,
    Withheld,
)
from factai.reading import CoverageOutcome, Observation, Plan


@dataclass(frozen=True)
class StatusReport:
    """The state, where its archive is, and what the archive knows in it."""

    state: State
    archive: Path
    # Every finding of the archive, valid or not: their names are unique among all.
    findings: tuple[KnownFinding, ...]
    # The claims waiting, of the observations that hold.
    pending: int
    # The observations that sent text the current protection rules reserve.
    exposed: tuple[str, ...]


@dataclass(frozen=True)
class UnitReport:
    """A unit with its text, or with why it has none to show."""

    unit: Unit
    # None when the unit has no text to show.
    shown: ShownText | None
    tokens: int | None
    # shown, excluded or unavailable, with the reason of the last two.
    outcome: str
    reason: str | None
    # At most so many lines are shown; None for all of them.
    most_lines: int | None
    # The spaces and tabs before the unit on its first line: the line starts there.
    indent: str = ""


@dataclass(frozen=True)
class MapRow:
    """A folder or a unit of the state, as one row of the tree."""

    key: str
    # The shortest text that names it alone, as the console writes it.
    written: str
    # 0 for the container the tree starts from.
    level: int
    # The key of the row that holds it; None for the root.
    container: str | None
    folder: bool
    kind: str
    subtype: str
    lines: tuple[int, int] | None
    tokens: int | None
    # As for show; None for a folder.
    outcome: str | None
    reason: str | None
    # For a unit: the units inside it, apart from the values, and its values.
    inside: int | None
    values: int | None
    # For a folder: the documents and the folders directly inside it.
    documents: int | None
    folders: int | None


@dataclass(frozen=True)
class MapReport:
    container: MapRow
    depth: int
    rows: tuple[MapRow, ...]


@dataclass(frozen=True)
class AnchorReport:
    finding: str
    # Counted from 1, in the order of the anchors.
    number: int
    unit: str
    anchor: Anchor | Withheld


class FindingsView(Enum):
    VALID = "valid"
    DECAYED = "decayed"
    PENDING = "pending"


class FindingsForm(Enum):
    """How the findings that hold are shown: the index, one observation, or all."""

    INDEX = "index"
    ONE = "one"
    ALL = "all"


@dataclass(frozen=True)
class FindingsReport:
    """What the archive knows in a state, and which part of it a person asked for."""

    view: FindingsView
    form: FindingsForm
    # With --all: the claims of decayed observations, and the unreadable elements.
    every: bool
    # Every finding of the archive: their names are unique among all.
    findings: tuple[KnownFinding, ...]
    # Every observation of the archive, oldest first.
    observations: tuple[str, ...]
    # The claims listed, and how many wait in the observations that hold.
    pending: tuple[KnownClaim, ...]
    waiting: int
    unreadable: tuple[KnownUnreadable, ...]
    # The lens of each observation whose claims or elements are listed.
    lenses: Mapping[str, str]
    # The observations that hold, in the order they were made.
    valid: tuple[KnownObservation, ...] = ()
    # With one observation: that one, valid or not; None when there is none to show.
    chosen: KnownObservation | None = None
    # Every claim waiting, of observations valid or not.
    waiting_claims: tuple[KnownClaim, ...] = ()


@dataclass(frozen=True)
class AskReport:
    """An observation of `ask`, new or reused, with what its reply left in the archive."""

    observation: Observation
    reused: bool
    # Produced or confirmed by its claims, each once.
    findings: tuple[KnownFinding, ...]
    pending: tuple[KnownClaim, ...]
    unreadable: tuple[KnownUnreadable, ...]
    # How many claims were read from the reply.
    claims: int
    # Every outcome of its coverage, never_shown included, with how many units have it.
    coverage: Mapping[CoverageOutcome, int]
    starting_points_read: int
    # Every observation of the archive, oldest first.
    observations: tuple[str, ...]


@dataclass(frozen=True)
class PlanReport:
    """What an observation would read: the model is not called."""

    plan: Plan


@dataclass(frozen=True)
class SentText:
    """A text an observation kept: what it is, and the text itself when asked for."""

    fingerprint: str
    # None when the text was not asked for.
    text: str | Withheld | None


@dataclass(frozen=True)
class ReadingSent:
    number: int
    key: str
    tokens: int
    sent: SentText


@dataclass(frozen=True)
class ReplyKept:
    # Of the reply as kept, in UTF-8.
    size: int
    kept: SentText


@dataclass(frozen=True)
class ObservationBlock:
    """An observation as `why` shows it, with what each form adds."""

    known: KnownObservation
    readings: tuple[ReadingSent, ...]
    reply: ReplyKept | None
    # The claim of the observation behind a finding.
    claim: KnownClaim | None = None
    # When the observation itself was named: its claims, unreadable elements, coverage.
    claims: tuple[KnownClaim, ...] | None = None
    unreadable: tuple[KnownUnreadable, ...] = ()
    coverage: Mapping[CoverageOutcome, int] | None = None
    starting_points_read: int = 0


@dataclass(frozen=True)
class WhyReport:
    """What a finding stands on, where a claim comes from, or what an observation did."""

    finding: KnownFinding | None
    claim: KnownClaim | None
    blocks: tuple[ObservationBlock, ...]
    # Every observation of the archive, oldest first.
    observations: tuple[str, ...]
    # Whether the kept texts were asked for.
    texts: bool
