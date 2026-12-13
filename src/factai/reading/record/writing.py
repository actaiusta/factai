"""An observation written in the archive, whole."""

import sqlite3
from datetime import UTC, datetime

from factai.store import StoredTexts
from factai.store.tables import observations as tables
from factai.store.tables.observations import StoredObservation

from ..identity import observation_id
from ..observation import Observed
from .model import Observation
from .rows import coverage_rows, reading_rows, step_rows


def keep_texts(texts: StoredTexts, observed: Observed) -> None:
    """Keep every text an observation sent or received; to be done before it is written."""
    for fingerprint, text in observed.texts.items():
        if texts.add(text) != fingerprint:
            raise ValueError(
                "a text of the observation is not the one its record names"
            )


def write(
    connection: sqlite3.Connection,
    observed: Observed,
    *,
    created_at: datetime,
    factai_version: str,
) -> Observation:
    """Write an observation and return it with its identifier; inside one transaction.

    The run is taken here, where no other process can take the same one.
    """
    if created_at.tzinfo is None:
        raise ValueError("the moment of an observation says its time zone")
    moment = created_at.astimezone(UTC).replace(microsecond=0)
    identity = observed.identity
    base = identity.fingerprint
    run = tables.last_run(connection, base) + 1
    observation = Observation(
        id=observation_id(identity, run),
        run=run,
        identity=identity,
        state_structure=observed.state_structure,
        status=observed.status,
        cause=observed.cause,
        created_at=moment,
        factai_version=factai_version,
        record=observed.record,
    )
    tables.write_observation(
        connection,
        StoredObservation(
            id=observation.id,
            base_identity=base,
            run=run,
            state=identity.state,
            state_structure=observed.state_structure,
            identity=identity.written(),
            status=observed.status.value,
            cause=None if observed.cause is None else observed.cause.value,
            created_at=moment.isoformat(),
            factai_version=factai_version,
        ),
        step_rows(observed.record),
        reading_rows(observed.record),
        coverage_rows(observed.record),
    )
    return observation
