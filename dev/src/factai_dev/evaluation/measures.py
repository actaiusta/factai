"""The measures of the evaluation, worked out from what the runs recorded."""

import math
import statistics
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

# The normal quantile of a 95% interval.
_Z = 1.959964


@dataclass(frozen=True)
class Request:
    """A request to the model: factai's estimate, the provider's counts, the time it took."""

    estimated: int
    input_tokens: int | None
    output_tokens: int | None
    duration_ms: int


@dataclass(frozen=True)
class Claimed:
    """A claim of a reply, with its needs as (kind, detail) and its citations counted."""

    id: str
    state: str
    needs: tuple[tuple[str, str | None], ...]
    citations: int
    text_not_found: int
    # Whether an anchor of the claim holds a placeholder of reserved text.
    cites_reserved: bool


@dataclass(frozen=True)
class Observed:
    """What the evaluation measures of the observation of one case."""

    case: str
    set: str
    observation: str
    status: str
    cause: str | None
    provider: str
    # code, documentation or mixed: the formats of what it read.
    kind: str
    tokens_read: int
    requests: tuple[Request, ...]
    corrections_not_sent: int
    claims: tuple[Claimed, ...]
    # Each anchor of its claims, as (claim, whether its text is the stretch shown there).
    anchors: tuple[tuple[str, bool], ...]
    # The label of each placeholder in its readings: what the model did not see.
    reserved: tuple[str, ...]
    # identical, differs or read_otherwise.
    replay: str


@dataclass(frozen=True)
class Share:
    count: int
    total: int

    @property
    def interval(self) -> tuple[float, float]:
        """The Wilson interval at 95%."""
        if self.total == 0:
            return (0.0, 1.0)
        n, p = self.total, self.count / self.total
        middle = (p + _Z**2 / (2 * n)) / (1 + _Z**2 / n)
        half = _Z * math.sqrt(p * (1 - p) / n + _Z**2 / (4 * n**2)) / (1 + _Z**2 / n)
        return (max(0.0, middle - half), min(1.0, middle + half))


@dataclass(frozen=True)
class Spread:
    median: float
    ninetieth: float


def ninetieth(values: Sequence[float]) -> float:
    """The 90th percentile by nearest rank: a value that was measured."""
    ordered = sorted(values)
    return ordered[math.ceil(0.9 * len(ordered)) - 1]


def spread(values: Sequence[float]) -> Spread | None:
    if not values:
        return None
    return Spread(statistics.median(values), ninetieth(values))


def anchors_outside(observed: Sequence[Observed]) -> tuple[Share, tuple[str, ...]]:
    """Return the anchors whose text is not the stretch shown, and their claims."""
    anchors = [anchor for one in observed for anchor in one.anchors]
    outside = [claim for claim, inside in anchors if not inside]
    return Share(len(outside), len(anchors)), tuple(dict.fromkeys(outside))


def claims_by_state(observed: Sequence[Observed]) -> Counter[str]:
    return Counter(claim.state for one in observed for claim in one.claims)


def pending_by_need(observed: Sequence[Observed]) -> Counter[str]:
    """Count the pending claims by each need they have, a need once in a claim."""
    return Counter(
        kind if detail is None else f"{kind} {detail}"
        for one in observed
        for claim in one.claims
        if claim.state == "pending"
        for kind, detail in dict.fromkeys(claim.needs)
    )


def text_not_found(observed: Sequence[Observed]) -> Share:
    claims = [claim for one in observed for claim in one.claims]
    return Share(
        sum(claim.text_not_found for claim in claims),
        sum(claim.citations for claim in claims),
    )


def replays(observed: Sequence[Observed]) -> Share:
    return Share(sum(one.replay == "identical" for one in observed), len(observed))


def estimate_errors(observed: Sequence[Observed]) -> dict[str, list[float]]:
    """The relative error of the estimate of each request the provider counted, by kind."""
    errors: dict[str, list[float]] = {"all": []}
    for one in observed:
        for request in one.requests:
            if request.input_tokens:
                error = (
                    abs(request.estimated - request.input_tokens) / request.input_tokens
                )
                errors["all"].append(error)
                errors.setdefault(one.kind, []).append(error)
    return errors


def cost(observed: Sequence[Observed]) -> dict[str, Spread | None]:
    """Tokens in and out as the provider counts them, and seconds, by observation.

    Tokens count only the observations whose every request the provider counted.
    """
    asked = [one for one in observed if one.requests]
    counted = [
        one
        for one in asked
        if all(
            r.input_tokens is not None and r.output_tokens is not None
            for r in one.requests
        )
    ]
    return {
        "input tokens": spread(
            [sum(r.input_tokens or 0 for r in one.requests) for one in counted]
        ),
        "output tokens": spread(
            [sum(r.output_tokens or 0 for r in one.requests) for one in counted]
        ),
        "seconds with the model": spread(
            [sum(r.duration_ms for r in one.requests) / 1000 for one in asked]
        ),
    }


def claims_per_thousand(observed: Sequence[Observed]) -> Spread | None:
    """Claims written for each 1,000 tokens read, by observation."""
    return spread(
        [
            len(one.claims) * 1000 / one.tokens_read
            for one in observed
            if one.tokens_read
        ]
    )


@dataclass(frozen=True)
class Reserved:
    """How much the protection hid of what the cases read, and which claims cite it."""

    observations: Share
    # By label of the placeholder: how many in all the readings.
    placeholders: Mapping[str, int]
    claims: tuple[str, ...]


def reserved_text(observed: Sequence[Observed]) -> Reserved:
    """Return the readings with reserved text, its placeholders by kind, the claims citing it."""
    return Reserved(
        Share(sum(bool(one.reserved) for one in observed), len(observed)),
        dict(
            sorted(Counter(label for one in observed for label in one.reserved).items())
        ),
        tuple(
            claim.id for one in observed for claim in one.claims if claim.cites_reserved
        ),
    )
