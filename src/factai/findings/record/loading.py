"""Claims and findings read back from the archive."""

import json
import sqlite3

from factai.store import StoredTexts
from factai.store.tables import claims as claim_tables
from factai.store.tables import findings as finding_tables
from factai.store.tables.claims import WHOLE_REPLY, StoredClaim

from ..model import (
    Anchored,
    Claim,
    Finding,
    Support,
    UnreadableElement,
)
from ..written import (
    anchor_of,
    cited_of,
    need_of,
    objects,
    pertinence_of,
    state_of,
)


class ClaimsUnreadable(Exception):
    """What the archive keeps of the claims of an observation, or of a finding, cannot be read back."""

    def __init__(self, name: str) -> None:
        super().__init__(name)
        # The observation or the finding.
        self.name = name


def recorded(
    connection: sqlite3.Connection, texts: StoredTexts, observation: str
) -> Anchored:
    """Return what the reply of an observation gave, as it was recorded.

    Raises ClaimsUnreadable. The findings are not given again: they are read by name.
    """
    unreadable = claim_tables.read_unreadable(connection, observation)
    try:
        claims = tuple(
            _claim(stored)
            for stored in claim_tables.read_claims(connection, observation)
        )
    except (ValueError, KeyError, TypeError):
        # Not chained: the error may hold a text of the reply.
        raise ClaimsUnreadable(observation) from None
    return Anchored(
        claims=claims,
        unreadable=tuple(
            UnreadableElement(one.position, texts.read(one.text))
            for one in unreadable
            if one.position != WHOLE_REPLY
        ),
        unreadable_reply=next(
            (one.text for one in unreadable if one.position == WHOLE_REPLY), None
        ),
    )


def finding(connection: sqlite3.Connection, name: str) -> Finding | None:
    """Return a finding with its supports, or None; raise ClaimsUnreadable."""
    stored = finding_tables.read_finding(connection, name)
    if stored is None:
        return None
    try:
        return Finding(
            id=stored.id,
            statement=stored.statement,
            anchors=tuple(
                anchor_of(one) for one in objects(json.loads(stored.anchors))
            ),
            supports=tuple(
                Support(
                    observation=read.support.observation,
                    claim=read.support.claim,
                    consequence=read.consequence,
                    lens_name=read.support.lens_name,
                    lens_version=read.support.lens_version,
                    lens_fingerprint=read.support.lens_fingerprint,
                    input_kind=read.support.input_kind,
                    question=read.support.question,
                    pertinence=pertinence_of(read.support.pertinence),
                )
                for read in finding_tables.read_supports(connection, name)
            ),
            claim=stored.claim,
            first_seen=stored.first_seen,
        )
    except (ValueError, KeyError, TypeError):
        raise ClaimsUnreadable(name) from None


def _claim(stored: StoredClaim) -> Claim:
    return Claim(
        number=stored.number,
        statement=stored.statement,
        consequence=stored.consequence,
        citations=tuple(cited_of(one) for one in objects(json.loads(stored.citations))),
        state=state_of(stored.state),
        needs=tuple(need_of(one) for one in objects(json.loads(stored.needs))),
        pertinence=pertinence_of(stored.pertinence),
        finding=stored.finding,
    )
