"""What the reply of the model becomes: claims, what supports them and what they lack."""

from dataclasses import dataclass
from enum import Enum

SOURCE = "main"
TURN = 1


class HintState(Enum):
    """Whether a citation said where its text was, and whether that place exists."""

    VALID = "valid"
    INVALID = "invalid"
    ABSENT = "absent"


class Note(Enum):
    """What a reader of an anchor must know of it."""

    # The text holds a placeholder: the model did not see what it stands for.
    RESERVED_TEXT = "reserved_text"
    # The text was found in another place than the one the citation said.
    HINT_DIFFERS = "hint_differs"


class NeedKind(Enum):
    """What a citation lacks to be anchored."""

    SHOW = "show"
    PRECISE_QUOTE = "precise_quote"
    SOURCE = "source"
    # Not produced yet: listed so that whoever lists the needs already knows them.
    ANCHOR_KIND = "anchor_kind"
    EXTERNAL_SOURCE = "external_source"


class Detail(Enum):
    """Why a citation has its need."""

    NO_CITATIONS = "no_citations"
    TEXT_NOT_FOUND = "text_not_found"
    UNKNOWN_IDENTIFIER = "unknown_identifier"
    MALFORMED_CITATION = "malformed_citation"
    EMPTY_QUOTE = "empty_quote"
    UNIT_WITHOUT_QUOTE = "unit_without_quote"
    # With a number: the places of the shown text, or the units of the corpus, that
    # hold the citation, when they are more than one.
    POSITIONS = "positions"
    CANDIDATES = "candidates"


@dataclass(frozen=True)
class Need:
    kind: NeedKind
    detail: Detail | None = None
    count: int | None = None
    # Of a text to show: its unit, the fingerprint of the unit in the state of the
    # observation, the size it would have as a reading, and whether the budget the
    # observation had left would have held it.
    unit: str | None = None
    fingerprint: str | None = None
    size: int | None = None
    fits: bool | None = None


@dataclass(frozen=True)
class ControlLine:
    """A line of the unit of an anchor that decides by its syntax whether the anchored text runs."""

    # The same as in the file, as the lines of the anchor.
    line: int
    # As the model saw it, in the reading of the anchor.
    text: str


@dataclass(frozen=True)
class Anchor:
    """A citation found again, at one place, in the text the model received."""

    state: str
    # The innermost unit that holds the place.
    unit: str
    # Counted from the start of that unit, in its text with the reserved text hidden.
    interval: tuple[int, int]
    lines: tuple[int, int]
    # As the model wrote it.
    quote: str
    # As the model saw it: the stretch of the reading the citation was found in.
    text: str
    reading: int
    reading_fingerprint: str
    notes: tuple[Note, ...] = ()
    # Shown with the anchor, not cited: they take no part in the identity of a finding.
    control: tuple[ControlLine, ...] = ()


@dataclass(frozen=True)
class Cited:
    """A citation with what became of it: an anchor, or what it lacks."""

    # The citation as the model wrote it, as a JSON text.
    written: str
    hint: HintState
    anchor: Anchor | None = None
    need: Need | None = None


class ClaimState(Enum):
    ANCHORED = "anchored"
    PENDING = "pending"
    # Not produced yet: it needs a turn in which the model can withdraw a claim.
    REJECTED = "rejected"


class Pertinence(Enum):
    ANSWERS = "answers"
    INCIDENTAL = "incidental"


@dataclass(frozen=True)
class Claim:
    """An element of the reply that states something, with the outcome of its citations."""

    # Its place in the reply, from 1, elements that are no claims counted.
    number: int
    statement: str
    consequence: str
    citations: tuple[Cited, ...]
    state: ClaimState
    needs: tuple[Need, ...]
    pertinence: Pertinence | None
    # The finding it produced, when all its citations are anchored.
    finding: str | None = None


@dataclass(frozen=True)
class UnreadableElement:
    """An element of the reply that is no claim: its place stays taken."""

    number: int
    # The element as a JSON text.
    text: str


@dataclass(frozen=True)
class Found:
    """A finding as a reply produces it: what identifies it, and the anchors that show it."""

    id: str
    statement: str
    # In the order of the paths, then of where each starts and ends in its document.
    anchors: tuple[Anchor, ...]
    # The first claim of the reply that produced it, which gave statement and anchors.
    claim: int


@dataclass(frozen=True)
class Anchored:
    """Everything a reply gave."""

    claims: tuple[Claim, ...] = ()
    unreadable: tuple[UnreadableElement, ...] = ()
    # The fingerprint of a reply none of which could be read; None otherwise.
    unreadable_reply: str | None = None
    # One for each identifier, in the order of the first claim that produced it.
    findings: tuple[Found, ...] = ()


@dataclass(frozen=True)
class Observer:
    """The observation a reply belongs to, with what a finding says of where it comes from."""

    id: str
    state: str
    lens_name: str
    lens_version: str
    lens_fingerprint: str
    input_kind: str
    question: str


@dataclass(frozen=True)
class Support:
    """A claim that produced a finding, and the observation it was made in."""

    observation: str
    claim: str
    # What follows from the fact according to this observation: no anchor verifies it.
    consequence: str
    lens_name: str
    lens_version: str
    lens_fingerprint: str
    input_kind: str
    question: str
    pertinence: Pertinence | None


@dataclass(frozen=True)
class Finding:
    """A fact anchored to text the model received, as the archive keeps it."""

    id: str
    # As the model wrote it in the first claim that produced the finding.
    statement: str
    anchors: tuple[Anchor, ...]
    # From the first observation that gave one.
    supports: tuple[Support, ...]
    # The claim statement and anchors come from: the first written that produced it.
    claim: str
    # The state of the observation that produced it first.
    first_seen: str
