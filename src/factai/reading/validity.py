"""Whether an observation still holds: whether the units it read are still the same."""

import json
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import Enum

from factai.corpus import Document, State, StateReader, Unit, canonical_text
from factai.store import Archive
from factai.store.tables import observations as observation_tables
from factai.store.tables import validity as tables
from factai.store.tables.observations import StoredReading
from factai.store.tables.validity import StoredValidity


class Decay(Enum):
    """Why a reading no longer holds."""

    CHANGED = "changed"
    MISSING = "missing"
    # The same file, read differently by another version of factai or of Python.
    FACTAI_UPGRADE = "factai_upgrade"
    # The same file, with other text hidden by other rules.
    PROTECTION_CHANGED = "protection_changed"


@dataclass(frozen=True)
class Decayed:
    """A reading that no longer holds."""

    number: int
    key: str
    reasons: tuple[Decay, ...]


@dataclass(frozen=True)
class Validity:
    """Whether an observation holds in a state: it does when none of its readings decayed."""

    decayed: tuple[Decayed, ...] = ()

    @property
    def valid(self) -> bool:
        return not self.decayed


def decay(
    reading: StoredReading, document: Document | None, unit: Unit | None
) -> tuple[Decay, ...]:
    """Say why a reading no longer holds; nothing when it does.

    ``document`` is the document at the path of the reading in the state, and
    ``unit`` the unit there with the key of the reading.
    """
    if document is None or document.exclusion is not None or not document.readable:
        return (Decay.MISSING,)
    if unit is not None and unit.fingerprint == reading.fingerprint:
        return ()
    if document.bytes_fingerprint == reading.bytes_fingerprint:
        # The file is the same: what changed is how it is read.
        reasons = []
        if document.producer != reading.producer:
            reasons.append(Decay.FACTAI_UPGRADE)
        if document.rules_fingerprint != reading.rules_fingerprint:
            reasons.append(Decay.PROTECTION_CHANGED)
        if reasons:
            return tuple(reasons)
    return (Decay.MISSING,) if unit is None else (Decay.CHANGED,)


def validity_in(
    archive: Archive, state: State, reader: StateReader, observations: Iterable[str]
) -> dict[str, Validity]:
    """Return whether each observation holds in a state, working out what is not kept."""
    found: dict[str, Validity] = {}
    unknown: dict[str, tuple[StoredReading, ...]] = {}
    with archive.database.reading() as connection:
        for observation in observations:
            kept = tables.read_validity(connection, observation, state.id)
            if kept is not None:
                found[observation] = _read(kept.reasons)
            else:
                unknown[observation] = observation_tables.read_readings(
                    connection, observation
                )
    if not unknown:
        return found
    documents = {document.path: document for document in state.documents}
    worked_out = {
        observation: _validity(readings, documents, reader)
        for observation, readings in unknown.items()
    }
    with archive.database.transaction() as connection:
        for observation, validity in worked_out.items():
            tables.write_validity(
                connection,
                StoredValidity(
                    observation, state.id, validity.valid, _written(validity)
                ),
            )
    found.update(worked_out)
    return found


def _validity(
    readings: Sequence[StoredReading],
    documents: dict[str, Document],
    reader: StateReader,
) -> Validity:
    decayed = []
    for reading in readings:
        document = documents.get(reading.document)
        if (
            document is not None
            and document.obscured_fingerprint == reading.document_fingerprint
        ):
            # The whole document is as it was read: its units are not looked at.
            continue
        unit = None if document is None else reader.unit(reading.key)
        reasons = decay(reading, document, unit)
        if reasons:
            decayed.append(Decayed(reading.number, reading.key, reasons))
    return Validity(tuple(decayed))


def _written(validity: Validity) -> str:
    return canonical_text(
        [
            [one.number, one.key, [reason.value for reason in one.reasons]]
            for one in validity.decayed
        ]
    )


def _read(reasons: str) -> Validity:
    return Validity(
        tuple(
            Decayed(number, key, tuple(Decay(reason) for reason in why))
            for number, key, why in json.loads(reasons)
        )
    )
