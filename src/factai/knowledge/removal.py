"""Removing an observation whole, and what then holds of the findings it supported."""

import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass

from factai import findings, reading
from factai.corpus import canonical_text, path_of
from factai.store import Archive
from factai.store.tables import claims as claim_tables
from factai.store.tables import documents as document_tables
from factai.store.tables import findings as finding_tables
from factai.store.tables import observations as observation_tables
from factai.store.tables.findings import StoredFinding

from .known_observations import texts_of_record


@dataclass(frozen=True)
class FindingKept:
    finding: str
    # The other observations that support it, the earliest first.
    supported_by: tuple[str, ...]


@dataclass(frozen=True)
class ObservationRemoval:
    """What removing an observation takes away, and what it leaves."""

    observation: reading.Observation
    claims: int
    readings: int
    # The kept texts that no other observation and no document of a state uses.
    texts: tuple[str, ...]
    text_bytes: int
    findings_gone: tuple[str, ...]
    findings_kept: tuple[FindingKept, ...]


def removal_of(archive: Archive, observation: str) -> ObservationRemoval | None:
    """Say what removing an observation, by its whole name, would do; None if there is none.

    Raises reading.RecordUnreadable when its record cannot be read.
    """
    with archive.database.reading() as connection:
        loaded = reading.load(connection, observation)
        if loaded is None:
            return None
        claims = claim_tables.read_claims(connection, observation)
        own = _texts_of(connection, loaded)
        used = _used_by_others(connection, observation)
        gone: list[str] = []
        kept: list[FindingKept] = []
        for finding in finding_tables.findings_supported_by(connection, observation):
            others = _other_supports(connection, finding, observation)
            if others:
                kept.append(
                    FindingKept(
                        finding,
                        tuple(dict.fromkeys(one.observation for one in others)),
                    )
                )
            else:
                gone.append(finding)
    # A record that cannot be read may name any text: then none is freed.
    freed = () if used is None else tuple(sorted(own - used))
    return ObservationRemoval(
        observation=loaded,
        claims=len(claims),
        readings=len(loaded.record.readings),
        texts=freed,
        text_bytes=sum(archive.texts.size(fingerprint) for fingerprint in freed),
        findings_gone=tuple(gone),
        findings_kept=tuple(kept),
    )


def remove_observation(archive: Archive, removal: ObservationRemoval) -> None:
    """Remove the observation in one transaction, then the texts it alone used.

    A finding it was first written from takes its statement, anchors and first state
    from the claim of the earliest observation that still supports it. Raises
    findings.ClaimsUnreadable when that claim cannot be read.
    """
    name = removal.observation.id
    with archive.database.transaction() as connection:
        for kept in removal.findings_kept:
            stored = finding_tables.read_finding(connection, kept.finding)
            if stored is None or findings.observation_of(stored.claim) != name:
                continue
            first = _other_supports(connection, kept.finding, name)[0]
            finding_tables.write_source(
                connection, _taken_from(connection, archive, stored, first)
            )
        observation_tables.delete_observation(connection, name)
        finding_tables.delete_unsupported(connection, removal.findings_gone)
    # After the transaction: an interruption here leaves only texts no one uses.
    for fingerprint in removal.texts:
        archive.texts.remove(fingerprint)


def _other_supports(
    connection: sqlite3.Connection, finding: str, observation: str
) -> list[finding_tables.StoredSupport]:
    """The supports of a finding from other observations, the earliest first."""
    return [
        read.support
        for read in finding_tables.read_supports(connection, finding)
        if read.support.observation != observation
    ]


def _taken_from(
    connection: sqlite3.Connection,
    archive: Archive,
    stored: StoredFinding,
    support: finding_tables.StoredSupport,
) -> StoredFinding:
    recorded = findings.recorded(connection, archive.texts, support.observation)
    number = int(support.claim.rpartition(".")[2])
    claim = next(one for one in recorded.claims if one.number == number)
    source = observation_tables.read_observation(connection, support.observation)
    if source is None:
        raise LookupError("a support names an observation of the archive")
    anchors = _in_document_order(
        [cited.anchor for cited in claim.citations if cited.anchor is not None]
    )
    return StoredFinding(
        id=stored.id,
        statement=claim.statement,
        anchors=canonical_text([findings.anchor_object(one) for one in anchors]),
        claim=support.claim,
        first_seen=source.state,
    )


def _in_document_order(
    anchors: Sequence[findings.Anchor],
) -> tuple[findings.Anchor, ...]:
    """The anchors as a finding holds them: by document and place, each once.

    The place is told by the lines, which are those of the document, then by the
    interval inside the unit.
    """
    ordered = sorted(
        anchors,
        key=lambda one: (
            path_of(one.unit) or "",
            one.lines,
            one.unit,
            one.interval,
        ),
    )
    return tuple(dict.fromkeys(ordered))


def _texts_of(
    connection: sqlite3.Connection, observation: reading.Observation
) -> set[str]:
    named = texts_of_record(observation.record)
    named.update(
        one.text for one in claim_tables.read_unreadable(connection, observation.id)
    )
    return named


def _used_by_others(
    connection: sqlite3.Connection, observation: str
) -> set[str] | None:
    """The texts the other observations and the documents use; None if a record is unreadable."""
    used = set(document_tables.kept_text_names(connection))
    for other in observation_tables.read_observation_names(connection):
        if other == observation:
            continue
        try:
            loaded = reading.load(connection, other)
        except reading.RecordUnreadable:
            return None
        if loaded is not None:
            used |= _texts_of(connection, loaded)
    return used
