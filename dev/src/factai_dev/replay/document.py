"""The JSON document `factai-dev replay` writes for a script."""

from typing import Literal, cast

from pydantic import Field, JsonValue

from factai.view.envelope.fields import Fields

from ..common import Document, json_text
from .counts import Compared, Counts, NotReplayed, ReplayReport
from .differences import ABSENT, Change


class ChangeFields(Fields):
    element: int
    path: str
    recorded: JsonValue
    replayed: JsonValue


class AddedFields(Fields):
    """A change with nothing on the recorded side: the key is not written."""

    element: int
    path: str
    replayed: JsonValue


class RemovedFields(Fields):
    """A change with nothing on the replayed side: the key is not written."""

    element: int
    path: str
    recorded: JsonValue


class WithheldFields(Fields):
    """A change whose texts may not come out: where it is, not what it holds."""

    element: int
    path: str
    recorded: None = None
    replayed: None = None
    withheld: Literal["protection"] = "protection"


class CountsFields(Fields):
    recorded: dict[str, int]
    replayed: dict[str, int]

    @classmethod
    def of(cls, counts: Counts) -> "CountsFields":
        return cls(recorded=dict(counts.recorded), replayed=dict(counts.replayed))


class FindingsFields(Fields):
    lost: tuple[str, ...]
    gained: tuple[str, ...]
    unchanged: int


class ComparedFields(Fields):
    id: str
    outcome: Literal["identical", "differs"]
    elements: int
    differing: tuple[int, ...]
    changes: tuple[ChangeFields | AddedFields | RemovedFields | WithheldFields, ...]
    claims: CountsFields
    needs: CountsFields
    findings: FindingsFields


class StructureFields(Fields):
    recorded: str
    now: str


class NotReplayedFields(Fields):
    id: str
    outcome: Literal["read_otherwise"] = "read_otherwise"
    structure: StructureFields


class TransitionFields(Fields):
    # Named `from` in the JSON: the name is taken in Python.
    from_state: str = Field(serialization_alias="from")
    to: str
    count: int


class FindingCountsFields(Fields):
    lost: int
    gained: int
    unchanged: int


class TotalsFields(Fields):
    observations: int
    identical: int
    differs: int
    read_otherwise: int
    claims: CountsFields
    transitions: tuple[TransitionFields, ...]
    needs: CountsFields
    findings: FindingCountsFields


class ReplayDocument(Document):
    command: str = "replay"
    # Named `from` in the JSON: the name is taken in Python.
    replayed_from: Literal["answers"] = Field(
        default="answers", serialization_alias="from"
    )
    observations: tuple[ComparedFields | NotReplayedFields, ...]
    totals: TotalsFields


def replay_document(report: ReplayReport) -> str:
    """The replay as JSON in printable ASCII, ended by a line break."""
    return json_text(
        ReplayDocument(
            observations=tuple(_observation(one) for one in report.observations),
            totals=_totals(report),
        )
    )


def _observation(one: Compared | NotReplayed) -> ComparedFields | NotReplayedFields:
    if isinstance(one, NotReplayed):
        return NotReplayedFields(
            id=one.name, structure=StructureFields(recorded=one.recorded, now=one.now)
        )
    return ComparedFields(
        id=one.name,
        outcome="differs" if one.differing else "identical",
        elements=one.elements,
        differing=one.differing,
        changes=tuple(_change(change, one.texts_shown) for change in one.changes),
        claims=CountsFields.of(one.claims),
        needs=CountsFields.of(one.needs),
        findings=FindingsFields(
            lost=one.findings.lost,
            gained=one.findings.gained,
            unchanged=one.findings.unchanged,
        ),
    )


def _change(
    change: Change, texts_shown: bool
) -> ChangeFields | AddedFields | RemovedFields | WithheldFields:
    if not texts_shown:
        return WithheldFields(element=change.element, path=change.path)
    if change.recorded is ABSENT:
        return AddedFields(
            element=change.element, path=change.path, replayed=_json(change.replayed)
        )
    if change.replayed is ABSENT:
        return RemovedFields(
            element=change.element, path=change.path, recorded=_json(change.recorded)
        )
    return ChangeFields(
        element=change.element,
        path=change.path,
        recorded=_json(change.recorded),
        replayed=_json(change.replayed),
    )


def _totals(report: ReplayReport) -> TotalsFields:
    totals = report.totals
    outcomes = {outcome.value: count for outcome, count in totals.outcomes.items()}
    return TotalsFields(
        observations=totals.observations,
        identical=outcomes["identical"],
        differs=outcomes["differs"],
        read_otherwise=outcomes["read_otherwise"],
        claims=CountsFields.of(totals.claims),
        transitions=tuple(
            TransitionFields(from_state=before, to=after, count=count)
            for (before, after), count in sorted(totals.transitions.items())
        ),
        needs=CountsFields.of(totals.needs),
        findings=FindingCountsFields(
            lost=totals.lost, gained=totals.gained, unchanged=totals.unchanged
        ),
    )


def _json(value: object) -> JsonValue:
    # The elements are recorded forms of a reply, JSON values; the model checks them.
    return cast(JsonValue, value)
