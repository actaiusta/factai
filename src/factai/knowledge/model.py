"""What the archive knows, as it stands in one state, with what may not come out of it."""

from dataclasses import dataclass

from factai.findings import Anchor, Cited, ClaimState, Need, Pertinence
from factai.reading import Observation, Validity


@dataclass(frozen=True)
class Withheld:
    """In the place of a kept text that the current protection rules hold back.

    It comes out again when its observation holds in the state.
    """

    # The observation that produced the text.
    observation: str


@dataclass(frozen=True)
class Place:
    """Where an anchor is in the state a finding is looked at in."""

    path: str
    lines: tuple[int, int]


@dataclass(frozen=True)
class KnownSupport:
    """A claim that produced a finding, and how its observation stands."""

    observation: str
    claim: str
    consequence: str | Withheld
    lens_name: str
    lens_version: str
    lens_fingerprint: str
    input_kind: str
    question: str
    pertinence: Pertinence | None
    validity: Validity


@dataclass(frozen=True)
class KnownFinding:
    """A finding of the archive in a state: valid while one of its supports holds."""

    id: str
    statement: str | Withheld
    anchors: tuple[Anchor, ...] | Withheld
    # The unit of each anchor, in their order: they come out even when the text does not.
    units: tuple[str, ...]
    # From the first observation that gave one.
    supports: tuple[KnownSupport, ...]
    # The claim statement and anchors come from.
    claim: str
    first_seen: str
    # Where each anchor is in the state, in their order; None where it is not known.
    places: tuple[Place | None, ...]
    # For a decayed finding, whether every anchor still holds its text; None while valid.
    cited_in_place: bool | None

    @property
    def valid(self) -> bool:
        return any(support.validity.valid for support in self.supports)


@dataclass(frozen=True)
class Consequence:
    """What follows from a finding according to one observation: a deduction no anchor checks."""

    observation: str
    text: str


@dataclass(frozen=True)
class KnownClaim:
    """A claim of an observation, and how its observation stands."""

    id: str
    observation: str
    number: int
    state: ClaimState
    needs: tuple[Need, ...]
    pertinence: Pertinence | None
    finding: str | None
    statement: str | Withheld
    consequence: str | Withheld
    citations: tuple[Cited, ...] | Withheld
    # The units it was anchored to or would need shown: they come out even when the text does not.
    units: tuple[str, ...]
    validity: Validity


@dataclass(frozen=True)
class KnownUnreadable:
    """An element of a reply that is no claim; number 0 is a reply none of which could be read."""

    observation: str
    number: int
    text: str | Withheld
    validity: Validity


@dataclass(frozen=True)
class KnownObservation:
    """An observation as the archive keeps it, and how it stands; its record holds no kept text."""

    observation: Observation
    validity: Validity
    # Whether its kept texts may come out.
    shown: bool
