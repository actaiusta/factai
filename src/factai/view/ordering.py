"""The order findings are shown in, and why a decayed finding no longer holds."""

from dataclasses import dataclass

from factai.corpus import path_of
from factai.findings import Pertinence
from factai.knowledge import KnownFinding, Withheld

_PERTINENCE_ORDER = {Pertinence.ANSWERS: 0, Pertinence.INCIDENTAL: 1, None: 2}


@dataclass(frozen=True)
class DecayReason:
    reason: str
    # The whole key of the reading that changed or is no longer found.
    unit: str


def in_order(
    findings: tuple[KnownFinding, ...], observation: str | None = None
) -> tuple[KnownFinding, ...]:
    """Order findings by pertinence, then by path and start of the first anchor, then name.

    Where the anchor is in the state when it is known, where it was recorded otherwise.

    Under an observation a finding takes the pertinence it has there; in a list of no
    observation, the highest among the supports that count: those that hold, or all of
    them once none does.
    """
    return tuple(sorted(findings, key=lambda one: _place(one, observation)))


def decay_reasons(finding: KnownFinding) -> tuple[DecayReason, ...]:
    """Return each reason a reading of a support decayed, once, in the order of the supports."""
    reasons = (
        DecayReason(reason.value, decayed.key)
        for support in finding.supports
        for decayed in support.validity.decayed
        for reason in decayed.reasons
    )
    return tuple(dict.fromkeys(reasons))


def pertinence_of(finding: KnownFinding) -> Pertinence | None:
    """The highest pertinence among the supports that hold, or among all once none does."""
    supports = [one for one in finding.supports if one.validity.valid] or list(
        finding.supports
    )
    return min((one.pertinence for one in supports), key=_PERTINENCE_ORDER.__getitem__)


def pertinence_in(finding: KnownFinding, observation: str) -> Pertinence | None:
    """The pertinence the finding has in an observation: the highest of its claims there."""
    return min(
        (one.pertinence for one in finding.supports if one.observation == observation),
        key=_PERTINENCE_ORDER.__getitem__,
        default=None,
    )


def _place(finding: KnownFinding, observation: str | None) -> tuple[int, str, int, str]:
    pertinence = _PERTINENCE_ORDER[
        pertinence_of(finding)
        if observation is None
        else pertinence_in(finding, observation)
    ]
    place = finding.places[0]
    if place is not None:
        return pertinence, place.path, place.lines[0], finding.id
    path = path_of(finding.units[0]) or ""
    # Where the anchor starts is not known while its text is withheld; without a place
    # in the state, the lines it was recorded at keep the order steady.
    start = 0 if isinstance(finding.anchors, Withheld) else finding.anchors[0].lines[0]
    return pertinence, path, start, finding.id
