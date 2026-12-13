"""What the archives of the copies recorded of each run, read without the model."""

import dataclasses
from collections.abc import Iterator, Sequence
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path

from factai import findings, knowledge, reading
from factai.corpus import NothingToShow, StateReader, StateUnreadable, recorded_state
from factai.interfaces import Surroundings
from factai.store import Archive, ArchiveMissing

from ..common import open_recorded
from .corpora import copy_folder
from .judgments import Anchored, FoundFinding
from .measures import Claimed, Observed, Request
from .runs import Run

_KINDS = {frozenset({"python"}): "code", frozenset({"markdown"}): "documentation"}


class ObservationMissing(Exception):
    """The archive of the copy has not the observation of a case."""

    def __init__(self, case: str) -> None:
        super().__init__(case)
        self.case = case


@dataclass(frozen=True)
class Recorded:
    observed: tuple[Observed, ...]
    # Each finding of the claims, once, with the cases that gave it.
    found: tuple[FoundFinding, ...]


def recorded_runs(
    runs: Sequence[Run], work: Path, surroundings: Surroundings
) -> Recorded:
    """Read the observation of every run in the archive of its copy; raise ObservationMissing."""
    reading_from = dataclasses.replace(
        surroundings,
        environment={**surroundings.environment, "XDG_DATA_HOME": str(work / "data")},
    )
    observed: list[Observed] = []
    found: dict[str, FoundFinding] = {}
    with ExitStack() as stack:
        archives: dict[Path, Archive] = {}
        for run in runs:
            copy = copy_folder(run.url, work)
            if copy is None or not copy.is_dir():
                raise ObservationMissing(run.case)
            if copy not in archives:
                try:
                    archives[copy] = stack.enter_context(
                        open_recorded(reading_from, copy)
                    )
                except ArchiveMissing:
                    raise ObservationMissing(run.case) from None
            one, items = _observed(archives[copy], run)
            observed.append(one)
            for item in items:
                earlier = found.get(item.finding)
                found[item.finding] = (
                    item
                    if earlier is None
                    else dataclasses.replace(
                        earlier,
                        cases=(*earlier.cases, *item.cases),
                        sets=earlier.sets | item.sets,
                    )
                )
    return Recorded(tuple(observed), tuple(found.values()))


def _observed(archive: Archive, run: Run) -> tuple[Observed, list[FoundFinding]]:
    with archive.database.reading() as connection:
        made = reading.load(connection, run.observation)
        if made is None:
            raise ObservationMissing(run.case)
        replied = findings.recorded(connection, archive.texts, run.observation)
        produced = {
            claim.finding: findings.finding(connection, claim.finding)
            for claim in replied.claims
            if claim.finding is not None
        }
    state = recorded_state(archive, made.identity.state)
    if state is None:
        # Kept while an observation refers to it: one missing is a damaged archive.
        raise StateUnreadable(made.identity.state)
    reader = StateReader(state, archive)
    record = made.record
    replayed = knowledge.replay(archive, run.observation)
    observed = Observed(
        case=run.case,
        set=run.set,
        observation=run.observation,
        status=made.status.value,
        cause=None if made.cause is None else made.cause.value,
        provider=made.identity.model.provider,
        kind=_KINDS.get(
            frozenset(one.producer.split("/", 1)[0] for one in record.readings),
            "mixed",
        ),
        tokens_read=sum(
            step.size or 0
            for step in record.steps
            if step.phase is reading.Phase.READING
            and step.outcome is reading.Outcome.READ
        ),
        requests=tuple(
            Request(
                one.estimated_tokens,
                one.input_tokens,
                one.output_tokens,
                one.duration_ms,
            )
            for one in record.requests
        ),
        corrections_not_sent=0 if record.not_sent is None else 1,
        claims=tuple(_claimed(run.observation, claim) for claim in replied.claims),
        anchors=tuple(
            (
                findings.claim_id(run.observation, claim.number),
                _inside(anchor, made, archive, reader),
            )
            for claim in replied.claims
            for anchor in _anchors(claim)
        ),
        replay=_replay(replayed),
        reserved=tuple(
            replaced.kind.label
            for read in record.readings
            for replaced in read.replaced
        ),
    )
    items = [
        FoundFinding(
            "",
            name,
            (run.case,),
            frozenset({run.set}),
            finding.statement,
            tuple(
                Anchored(
                    one.unit,
                    _lines(one.lines),
                    one.text,
                    tuple((line.line, line.text) for line in one.control),
                )
                for one in finding.anchors
            ),
        )
        for name, finding in produced.items()
        if finding is not None
    ]
    return observed, items


def _claimed(observation: str, claim: findings.Claim) -> Claimed:
    needs = [cited.need for cited in claim.citations if cited.need is not None]
    return Claimed(
        findings.claim_id(observation, claim.number),
        claim.state.value,
        tuple(
            (need.kind.value, None if need.detail is None else need.detail.value)
            for need in claim.needs
        ),
        len(claim.citations),
        sum(
            need.kind is findings.NeedKind.SOURCE
            and need.detail is findings.Detail.TEXT_NOT_FOUND
            for need in needs
        ),
        any(findings.Note.RESERVED_TEXT in anchor.notes for anchor in _anchors(claim)),
    )


def _anchors(claim: findings.Claim) -> Iterator[findings.Anchor]:
    return (cited.anchor for cited in claim.citations if cited.anchor is not None)


def _inside(
    anchor: findings.Anchor,
    made: reading.Observation,
    archive: Archive,
    reader: StateReader,
) -> bool:
    """Tell whether the text of an anchor is the stretch of its reading at its place."""
    read = next(
        (one for one in made.record.readings if one.number == anchor.reading), None
    )
    if (
        read is None
        or read.fingerprint != anchor.reading_fingerprint
        or anchor.state != made.identity.state
    ):
        return False
    shown = archive.texts.read(read.fingerprint)
    start, end = anchor.interval
    if anchor.unit == read.key:
        return shown[start:end] == anchor.text
    # A unit inside the reading: its interval counts in its own text.
    try:
        unit = next(
            one for one in reader.units(read.document) if one.key == anchor.unit
        )
        text = reader.text(unit).text
    except (StopIteration, KeyError, NothingToShow):
        return False
    return (
        unit.interval is not None
        and read.interval[0] <= unit.interval[0]
        and unit.interval[1] <= read.interval[1]
        and text[start:end] == anchor.text
        and anchor.text in shown
    )


def _replay(replayed: knowledge.Replayed | knowledge.ReadDifferently | None) -> str:
    if isinstance(replayed, knowledge.Replayed):
        return "differs" if replayed.differing else "identical"
    return "read_otherwise"


def _lines(lines: tuple[int, int]) -> str:
    first, last = lines
    return str(first) if first == last else f"{first}-{last}"
