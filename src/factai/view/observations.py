"""The observations `findings` shows, each with its findings, and whether it was answered."""

from collections.abc import Sequence
from dataclasses import dataclass

from factai.findings import Pertinence
from factai.knowledge import KnownClaim, KnownFinding, KnownObservation
from factai.reading import Status

from .ordering import in_order


@dataclass(frozen=True)
class Unanswered:
    """No finding of a complete observation answers its question, as the model marked them.

    ``unmarked`` claims have no pertinence; ``pending`` claims marked as answers wait.
    """

    unmarked: int
    pending: int


@dataclass(frozen=True)
class ShownObservation:
    known: KnownObservation
    # The findings that hold and that it supports, in the order of its answer.
    findings: tuple[KnownFinding, ...]
    # Of them, those no earlier valid observation supports: written whole under it.
    new: frozenset[str]
    # Of its findings, those that no longer hold.
    decayed: int
    pending: int
    unanswered: Unanswered | None

    @property
    def name(self) -> str:
        return self.known.observation.id


def unanswered(
    name: str,
    status: Status,
    findings: Sequence[KnownFinding],
    claims: Sequence[KnownClaim],
) -> Unanswered | None:
    """Say how a complete observation was left without an answer; None if it has one.

    ``findings`` are those it supports, ``claims`` the claims waiting. One that is not
    complete may have had no reply from the model: its status says so instead.
    """
    if status is not Status.COMPLETE:
        return None
    marks = [
        one.pertinence
        for finding in findings
        for one in finding.supports
        if one.observation == name
    ]
    if Pertinence.ANSWERS in marks:
        return None
    waiting = [claim.pertinence for claim in claims if claim.observation == name]
    return Unanswered(
        unmarked=(marks + waiting).count(None),
        pending=waiting.count(Pertinence.ANSWERS),
    )


def shown_observations(
    valid: Sequence[KnownObservation],
    shown: Sequence[KnownObservation],
    findings: Sequence[KnownFinding],
    claims: Sequence[KnownClaim],
) -> tuple[ShownObservation, ...]:
    """Each observation of ``shown`` with its findings, counted against ``valid``.

    ``valid`` are the observations that hold, in the order they were made: a finding
    is new under the first of them that supports it. ``findings`` are every finding
    of the archive, ``claims`` every claim waiting.
    """
    order = [one.observation.id for one in valid]
    first: dict[str, str] = {}
    for finding in findings:
        holders = [one.observation for one in finding.supports if one.validity.valid]
        earliest = min(
            (name for name in holders if name in order),
            key=order.index,
            default=None,
        )
        if earliest is not None:
            first[finding.id] = earliest
    made = []
    for observation in shown:
        name = observation.observation.id
        own = [
            finding
            for finding in findings
            if any(one.observation == name for one in finding.supports)
        ]
        holding = in_order(tuple(one for one in own if one.valid), name)
        made.append(
            ShownObservation(
                known=observation,
                findings=holding,
                new=frozenset(one.id for one in holding if first.get(one.id) == name),
                decayed=sum(not one.valid for one in own),
                pending=sum(claim.observation == name for claim in claims),
                unanswered=unanswered(
                    name, observation.observation.status, own, claims
                ),
            )
        )
    return tuple(made)


def also_holding(
    finding: KnownFinding, observation: str, order: Sequence[str]
) -> tuple[str, ...]:
    """The other observations that hold the finding, in the order they were made."""
    return tuple(
        sorted(
            {
                one.observation
                for one in finding.supports
                if one.validity.valid and one.observation != observation
            },
            key=order.index,
        )
    )
