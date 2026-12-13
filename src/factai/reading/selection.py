"""The direct policy: the starting points are read, in an order that reads no text twice."""

from collections.abc import Sequence
from dataclasses import dataclass

from factai.corpus import Document, State, StateReader, Unit

from . import prompt
from .asking import Asked
from .estimate import tokens, tokens_of
from .record.model import RESERVED, Outcome, Phase, ReadingRecord, Step


@dataclass(frozen=True)
class Reading:
    """A unit to send to the model: what is recorded of it, and its text."""

    record: ReadingRecord
    text: str

    @property
    def block(self) -> str:
        """The reading as it is sent."""
        record = self.record
        return prompt.reading_block(
            record.number, record.key, record.lines, self.text, record.fingerprint
        )


@dataclass(frozen=True)
class Selection:
    # Those settled without trying to read, then those tried, in the order of the trial.
    steps: tuple[Step, ...]
    readings: tuple[Reading, ...]


@dataclass(frozen=True)
class _Candidate:
    unit: Unit
    document: Document
    interval: tuple[int, int]

    def holds(self, other: "_Candidate") -> bool:
        """Tell whether the text of another candidate is inside the text of this one."""
        return (
            self.unit.document == other.unit.document
            and self.interval[0] <= other.interval[0]
            and other.interval[1] <= self.interval[1]
        )


def select(asked: Asked, state: State, reader: StateReader, budget: int) -> Selection:
    """Choose what is read of the starting points, within a budget in tokens."""
    documents = {document.path: document for document in state.documents}
    steps = []
    candidates = []
    for key in asked.starting_points:
        unit = reader.unit(key)
        if unit is None:
            raise LookupError("a starting point is not a unit of the state")
        document = documents[unit.document]
        if document.exclusion is not None:
            reason = document.exclusion.value
            steps.append(Step(Phase.SELECTION, key, Outcome.EXCLUDED, reason))
        elif not document.readable or not unit.has_text or unit.interval is None:
            steps.append(Step(Phase.SELECTION, key, Outcome.UNAVAILABLE, RESERVED))
        else:
            candidates.append(_Candidate(unit, document, unit.interval))
    readings: list[Reading] = []
    read: list[_Candidate] = []
    left = budget
    for candidate in _by_level(candidates):
        key = candidate.unit.key
        container = next((one for one in read if one.holds(candidate)), None)
        if container is not None:
            via = container.unit.key
            steps.append(Step(Phase.READING, key, Outcome.CONTAINED, via=via))
            continue
        tried = _reading(len(readings) + 1, candidate, reader)
        size = tokens(tried.block)
        if size > left:
            # The next ones are tried all the same: a small one may still fit.
            steps.append(Step(Phase.READING, key, Outcome.NOT_READ_BUDGET, size=size))
            continue
        left -= size
        readings.append(tried)
        read.append(candidate)
        steps.append(
            Step(
                Phase.READING, key, Outcome.READ, size=size, reading=tried.record.number
            )
        )
    return Selection(tuple(steps), tuple(readings))


def _by_level(candidates: Sequence[_Candidate]) -> list[_Candidate]:
    """Order the candidates so that one comes after every candidate that holds it.

    The order of the keys is not enough: in Markdown a section may come before the
    section it is in, and would be read twice.
    """
    levels = [
        sum(other.holds(one) for other in candidates if other is not one)
        for one in candidates
    ]
    ordered = sorted(zip(levels, range(len(candidates)), strict=True))
    return [candidates[index] for _, index in ordered]


def _reading(number: int, candidate: _Candidate, reader: StateReader) -> Reading:
    unit, document = candidate.unit, candidate.document
    shown = reader.text(unit)
    if (
        unit.lines is None
        or document.obscured_fingerprint is None
        or document.producer is None
        or document.rules_fingerprint is None
    ):
        raise LookupError("a document that is read has its text and how it was made")
    record = ReadingRecord(
        number=number,
        key=unit.key,
        document=document.path,
        bytes_fingerprint=document.bytes_fingerprint,
        document_fingerprint=document.obscured_fingerprint,
        producer=document.producer,
        rules_fingerprint=document.rules_fingerprint,
        interval=candidate.interval,
        dropped_after_first=shown.dropped_after_first,
        lines=unit.lines,
        fingerprint=shown.fingerprint,
        replaced=shown.replaced,
    )
    return Reading(record, shown.text)


def size_as_reading(unit: Unit, number: int) -> int | None:
    """Return the estimated size a unit would have as the reading of a number.

    None for a unit with nothing to show. The text of the unit is not read.
    """
    if (
        not unit.has_text
        or unit.lines is None
        or unit.fingerprint is None
        or unit.characters is None
    ):
        return None
    return tokens_of(
        prompt.reading_block_length(
            number,
            unit.key,
            unit.lines,
            unit.fingerprint,
            unit.characters,
            unit.ends_with_line_end,
        )
    )
