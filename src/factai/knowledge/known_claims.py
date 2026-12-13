"""The claims and the unreadable elements of the archive, with how their observations stand."""

from factai import findings
from factai.findings import ClaimState, NeedKind
from factai.store import Archive
from factai.store.tables.claims import WHOLE_REPLY

from .model import KnownClaim, KnownUnreadable, Withheld
from .standing import Standing


def claims_of(
    archive: Archive, standing: Standing, observation: str
) -> tuple[KnownClaim, ...]:
    """Return the claims of an observation, in the order of its reply.

    Raises findings.ClaimsUnreadable.
    """
    with archive.database.reading() as connection:
        recorded = findings.recorded(connection, archive.texts, observation)
    return tuple(_known(observation, claim, standing) for claim in recorded.claims)


def known_claim(archive: Archive, standing: Standing, name: str) -> KnownClaim | None:
    """Return a claim by its whole name, or None."""
    observation = findings.observation_of(name)
    if observation not in standing.validity:
        return None
    return next(
        (
            claim
            for claim in claims_of(archive, standing, observation)
            if claim.id == name
        ),
        None,
    )


def pending_claims(
    archive: Archive, standing: Standing, *, of_decayed: bool
) -> tuple[KnownClaim, ...]:
    """Return the claims waiting for what they need, of the observations that hold.

    A claim follows its observation: with one that decayed, it is given only when
    asked for.
    """
    return tuple(
        claim
        for observation in standing.observations
        if of_decayed or standing.holds(observation)
        for claim in claims_of(archive, standing, observation)
        if claim.state is ClaimState.PENDING
    )


def unreadable(
    archive: Archive, standing: Standing, *, of_decayed: bool
) -> tuple[KnownUnreadable, ...]:
    """Return the elements of replies that are no claims, of the observations that hold."""
    found = []
    for observation in standing.observations:
        if not (of_decayed or standing.holds(observation)):
            continue
        shown = standing.may_show(observation)
        with archive.database.reading() as connection:
            recorded = findings.recorded(connection, archive.texts, observation)
        validity = standing.validity[observation]
        if recorded.unreadable_reply is not None:
            found.append(
                KnownUnreadable(
                    observation,
                    WHOLE_REPLY,
                    archive.texts.read(recorded.unreadable_reply)
                    if shown
                    else Withheld(observation),
                    validity,
                )
            )
        found.extend(
            KnownUnreadable(
                observation,
                element.number,
                element.text if shown else Withheld(observation),
                validity,
            )
            for element in recorded.unreadable
        )
    return tuple(found)


def _known(observation: str, claim: findings.Claim, standing: Standing) -> KnownClaim:
    shown = standing.may_show(observation)
    units = [cited.anchor.unit for cited in claim.citations if cited.anchor is not None]
    units.extend(
        need.unit
        for need in claim.needs
        if need.kind is NeedKind.SHOW and need.unit is not None
    )
    return KnownClaim(
        id=findings.claim_id(observation, claim.number),
        observation=observation,
        number=claim.number,
        state=claim.state,
        needs=claim.needs,
        pertinence=claim.pertinence,
        finding=claim.finding,
        statement=claim.statement if shown else Withheld(observation),
        consequence=claim.consequence if shown else Withheld(observation),
        citations=claim.citations if shown else Withheld(observation),
        units=tuple(dict.fromkeys(units)),
        validity=standing.validity[observation],
    )
