"""The coverage of an observation: what it says of the units of the state."""

from collections.abc import Sequence

from factai.corpus import State, StateReader

from .record.model import (
    FULL,
    RESERVED,
    CoverageOutcome,
    Covered,
    Outcome,
    ReadingRecord,
    Step,
)


def coverage(
    steps: Sequence[Step],
    readings: Sequence[ReadingRecord],
    state: State,
    reader: StateReader,
    *,
    answered: bool,
) -> tuple[Covered, ...]:
    """Return the outcome of every unit that is not simply never shown, by key.

    ``answered`` is false when no reply of the model came for what was sent: then
    no unit is read, whatever was sent.
    """
    found: dict[str, Covered] = {}
    for document in state.documents:
        if document.exclusion is not None:
            root = reader.units(document.path)[0].key
            reason = document.exclusion.value
            found[root] = Covered(root, CoverageOutcome.EXCLUDED, reason)
        elif not document.readable:
            root = reader.units(document.path)[0].key
            found[root] = Covered(root, CoverageOutcome.UNAVAILABLE, RESERVED)
    for step in steps:
        if step.outcome is Outcome.UNAVAILABLE:
            found[step.start] = Covered(
                step.start, CoverageOutcome.UNAVAILABLE, RESERVED
            )
        elif step.outcome is Outcome.NOT_READ_BUDGET:
            found[step.start] = Covered(step.start, CoverageOutcome.NOT_READ_BUDGET)
    if answered:
        read: dict[str, Covered] = {}
        for reading in readings:
            start, end = reading.interval
            for unit in reader.units(reading.document):
                inside = (
                    unit.interval is not None
                    and start <= unit.interval[0]
                    and unit.interval[1] <= end
                )
                if inside:
                    read.setdefault(
                        unit.key,
                        Covered(
                            unit.key,
                            CoverageOutcome.READ,
                            representation=FULL,
                            via=reading.key,
                            placeholders=reader.reserved_in(unit) > 0,
                        ),
                    )
        # A unit whose text was inside a reading was received, whatever else is
        # said of it.
        found.update(read)
    return tuple(found[key] for key in sorted(found))
