"""What an observation says of the units of the state it observed, counted."""

from collections import Counter
from dataclasses import dataclass

from factai.corpus import State, StateReader, recorded_state
from factai.reading import CoverageOutcome, Observation
from factai.store import Archive

# The outcomes this version gives, in the order the console names them.
_OUTCOMES = (
    CoverageOutcome.READ,
    CoverageOutcome.NOT_READ_BUDGET,
    CoverageOutcome.UNAVAILABLE,
    CoverageOutcome.EXCLUDED,
    CoverageOutcome.NEVER_SHOWN,
)


@dataclass(frozen=True)
class Covering:
    # How many units have each outcome; never_shown are the units with no other.
    counts: dict[CoverageOutcome, int]
    starting_points_read: int


def covering(
    archive: Archive, state: State, reader: StateReader, observation: Observation
) -> Covering:
    """Count the coverage of an observation on the units of its own state."""
    if observation.identity.state != state.id:
        # An observation of an earlier state: its units are kept with its structure.
        kept = recorded_state(archive, observation.identity.state)
        if kept is None:
            raise LookupError("the state an observation saw is kept with it")
        state, reader = kept, StateReader(kept, archive)
    units = sum(len(reader.units(document.path)) for document in state.documents)
    covered = {one.key: one.outcome for one in observation.record.coverage}
    counted = Counter(covered.values())
    counted[CoverageOutcome.NEVER_SHOWN] = units - len(covered)
    read = sum(
        covered.get(key) is CoverageOutcome.READ
        for key in observation.identity.asked.starting_points
    )
    return Covering({outcome: counted[outcome] for outcome in _OUTCOMES}, read)
