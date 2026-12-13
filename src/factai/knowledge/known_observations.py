"""The observations of the archive, and the texts each of them keeps."""

from factai import reading
from factai.store import Archive
from factai.store.tables import observations as tables

from .model import KnownObservation, Withheld
from .standing import Standing


class NotOfTheRecord(Exception):
    """A text was asked for with an observation whose record does not name it."""


def observation_names(archive: Archive) -> tuple[str, ...]:
    """Return the name of every observation of the archive, the earliest first."""
    with archive.database.reading() as connection:
        return tables.read_observation_names(connection)


def known_observation(
    archive: Archive, standing: Standing, name: str
) -> KnownObservation | None:
    """Return an observation by its whole name, or None; raise reading.RecordUnreadable."""
    if name not in standing.validity:
        return None
    with archive.database.reading() as connection:
        observation = reading.load(connection, name)
    if observation is None:
        return None
    return KnownObservation(
        observation, standing.validity[name], standing.may_show(name)
    )


def recorded_text(
    archive: Archive,
    standing: Standing,
    observation: reading.Observation,
    fingerprint: str,
) -> str | Withheld:
    """Return a text an observation kept: a reading, a part of a request, a reply.

    Only of that observation, as whether a text may come out is decided by the
    observation that kept it. Raises NotOfTheRecord.
    """
    if fingerprint not in texts_of_record(observation.record):
        raise NotOfTheRecord
    if not standing.may_show(observation.id):
        return Withheld(observation.id)
    return archive.texts.read(fingerprint)


def texts_of_record(record: reading.Record) -> set[str]:
    """The texts a record names: what was read, the parts of each request, each reply."""
    named = {one.fingerprint for one in record.readings}
    for request in record.requests:
        named.update(part.fingerprint for part in request.parts)
        if request.response is not None:
            named.add(request.response)
    return named
