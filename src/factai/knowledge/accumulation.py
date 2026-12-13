"""An observation written with what its reply gives: claims and findings, all or nothing."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from factai import findings, reading
from factai.corpus import State, StateReader
from factai.store import Archive


@dataclass(frozen=True)
class Accumulated:
    observation: reading.Observation
    anchored: findings.Anchored


def shown_readings(
    record: reading.Record, text_of: Callable[[str], str]
) -> tuple[findings.ShownReading, ...]:
    """Return the readings of a record as the anchoring takes them."""
    return tuple(
        findings.ShownReading(
            number=one.number,
            key=one.key,
            document=one.document,
            start=one.interval[0],
            dropped_after_first=one.dropped_after_first,
            first_line=one.lines[0],
            fingerprint=one.fingerprint,
            text=text_of(one.fingerprint),
        )
        for one in record.readings
    )


def anchored(
    observed: reading.Observed, *, state: State, reader: StateReader
) -> findings.Anchored:
    """Anchor the reply of an observation just made to the text it was shown."""
    return anchored_record(
        observed.identity,
        observed.cause,
        observed.record,
        observed.texts.__getitem__,
        state=state,
        reader=reader,
    )


def anchored_record(
    identity: reading.Identity,
    cause: reading.Cause | None,
    record: reading.Record,
    text_of: Callable[[str], str],
    *,
    state: State,
    reader: StateReader,
) -> findings.Anchored:
    """Anchor the reply a record holds, as when the observation was made.

    The reply is the last one: the reply to the correction, when one was asked. With
    an error of the provider there is none, even after a first reply: the model did
    not answer what it was asked last.
    """
    requests = record.requests
    last = requests[-1].response if requests else None
    answered = cause is not reading.Cause.PROVIDER_ERROR and last is not None
    readings = shown_readings(record, text_of)
    spent = sum(step.size or 0 for step in record.steps if step.reading is not None)
    return findings.anchor(
        text_of(last) if answered and last is not None else None,
        readings,
        cut=cause is reading.Cause.TRUNCATED,
        state=state,
        reader=reader,
        budget_left=identity.budget.reading - spent,
        # As one more reading, after those of the observation.
        size_of=lambda unit: reading.size_as_reading(unit, len(readings) + 1),
    )


def accumulate(
    archive: Archive,
    observed: reading.Observed,
    *,
    state: State,
    reader: StateReader,
    created_at: datetime,
    factai_version: str,
) -> Accumulated:
    """Write an observation with its claims and findings, in one transaction."""
    anchoring = anchored(observed, state=state, reader=reader)
    # Texts first: a text without a row is never read, a row without its text would be.
    reading.keep_texts(archive.texts, observed)
    findings.keep_texts(archive.texts, anchoring)
    with archive.database.transaction() as connection:
        observation = reading.write(
            connection, observed, created_at=created_at, factai_version=factai_version
        )
        identity = observation.identity
        findings.write(
            connection,
            anchoring,
            findings.Observer(
                id=observation.id,
                state=identity.state,
                lens_name=identity.lens.name,
                lens_version=identity.lens.version,
                lens_fingerprint=identity.lens.fingerprint,
                input_kind=identity.input_kind,
                question=identity.asked.question,
            ),
        )
    return Accumulated(observation, anchoring)
