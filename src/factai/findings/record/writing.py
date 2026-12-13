"""What a reply gave, written in the archive with the observation it belongs to."""

import sqlite3

from factai.corpus import canonical_text, text_fingerprint
from factai.store import StoredTexts
from factai.store.tables import claims as claim_tables
from factai.store.tables import findings as finding_tables
from factai.store.tables.claims import WHOLE_REPLY, StoredClaim, StoredUnreadable
from factai.store.tables.findings import StoredFinding, StoredSupport

from ..model import TURN, Anchored, Observer
from ..written import anchor_object, cited_object, need_object

_OBSERVATION_PREFIX = "O-"
_PREFIX = "A-"


def claim_id(observation: str, number: int) -> str:
    """Return the name of a claim: its observation and its place in the reply.

    Not a fingerprint of what it says: a claim is an event of an observation, and
    facts are recognised as findings.
    """
    return f"{_PREFIX}{observation.removeprefix(_OBSERVATION_PREFIX)}.{number}"


def observation_of(claim: str) -> str:
    """Return the name of the observation a claim belongs to."""
    number_at = claim.rindex(".")
    return _OBSERVATION_PREFIX + claim[len(_PREFIX) : number_at]


def keep_texts(texts: StoredTexts, anchored: Anchored) -> None:
    """Keep the elements that are no claims; to be done before the claims are written."""
    for element in anchored.unreadable:
        texts.add(element.text)


def write(
    connection: sqlite3.Connection, anchored: Anchored, observer: Observer
) -> None:
    """Write the claims and the findings of an observation; in the transaction that writes it."""
    finding_tables.write_findings(
        connection,
        (
            StoredFinding(
                id=found.id,
                statement=found.statement,
                anchors=canonical_text(
                    [anchor_object(anchor) for anchor in found.anchors]
                ),
                claim=claim_id(observer.id, found.claim),
                first_seen=observer.state,
            )
            for found in anchored.findings
        ),
    )
    claim_tables.write_claims(
        connection,
        (
            StoredClaim(
                id=claim_id(observer.id, claim.number),
                observation=observer.id,
                number=claim.number,
                turn=TURN,
                statement=claim.statement,
                consequence=claim.consequence,
                citations=canonical_text(
                    [cited_object(cited) for cited in claim.citations]
                ),
                state=claim.state.value,
                needs=canonical_text([need_object(need) for need in claim.needs]),
                pertinence=(
                    None if claim.pertinence is None else claim.pertinence.value
                ),
                finding=claim.finding,
            )
            for claim in anchored.claims
        ),
    )
    unreadable = [
        StoredUnreadable(element.number, text_fingerprint(element.text))
        for element in anchored.unreadable
    ]
    if anchored.unreadable_reply is not None:
        unreadable.append(StoredUnreadable(WHOLE_REPLY, anchored.unreadable_reply))
    claim_tables.write_unreadable(connection, observer.id, unreadable)
    finding_tables.write_supports(
        connection,
        (
            StoredSupport(
                finding=claim.finding,
                claim=claim_id(observer.id, claim.number),
                observation=observer.id,
                lens_name=observer.lens_name,
                lens_version=observer.lens_version,
                lens_fingerprint=observer.lens_fingerprint,
                input_kind=observer.input_kind,
                question=observer.question,
                pertinence=(
                    None if claim.pertinence is None else claim.pertinence.value
                ),
            )
            for claim in anchored.claims
            if claim.finding is not None
        ),
    )
