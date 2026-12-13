"""The reuse of an observation: the same question on the same text is not asked twice."""

from factai.corpus import State, StateReader
from factai.store import Archive
from factai.store.tables import observations as tables

from .identity import Identity
from .outcome import Cause
from .record.loading import loaded
from .record.model import Observation
from .validity import validity_in


def reusable(
    archive: Archive, identity: Identity, state: State, reader: StateReader
) -> Observation | None:
    """Return the latest observation that answers what is asked and still holds, if any."""
    with archive.database.reading() as connection:
        runs = [
            run
            for run in tables.read_runs(connection, identity.fingerprint)
            # No reply of the model came: shown again, it would repeat a failure
            # of the provider for as long as the text stays the same.
            if run.cause != Cause.PROVIDER_ERROR.value
        ]
    holds = validity_in(archive, state, reader, [run.id for run in runs])
    latest = next((run for run in runs if holds[run.id].valid), None)
    if latest is None:
        return None
    with archive.database.reading() as connection:
        return loaded(connection, latest)
