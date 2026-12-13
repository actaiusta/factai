"""The `data` of `factai status`: the summary of the state and of the knowledge."""

from factai.view.ordering import decay_reasons, in_order
from factai.view.report import StatusReport
from factai.view.summary import Counted, documents_summary

from .fields import Fields


class CountedFields(Fields):
    total: int
    # By reason, in the order of their names; a reason none gives is not there.
    reasons: dict[str, int]

    @classmethod
    def of(cls, counted: Counted) -> "CountedFields":
        return cls(total=counted.total, reasons=dict(counted.reasons))


class DocumentsFields(Fields):
    # The documents that are not excluded, shared out by format.
    total: int
    formats: dict[str, int]
    excluded: CountedFields
    # Among the total.
    not_readable: int
    not_documents: CountedFields


class KnowledgeFields(Fields):
    valid: int
    decayed: int
    pending: int


class ReasonFields(Fields):
    reason: str
    unit: str


class DecayedFields(Fields):
    id: str
    reasons: tuple[ReasonFields, ...]
    # Whether every anchor still holds its text in the state.
    cited_in_place: bool


class StatusData(Fields):
    archive: str
    documents: DocumentsFields
    knowledge: KnowledgeFields
    # Every decayed finding, in the order of the console.
    decayed: tuple[DecayedFields, ...]
    exposure: tuple[str, ...]


def status_data(report: StatusReport) -> StatusData:
    summary = documents_summary(report.state)
    decayed = in_order(tuple(one for one in report.findings if not one.valid))
    return StatusData(
        archive=str(report.archive),
        documents=DocumentsFields(
            total=summary.total,
            formats=dict(summary.formats),
            excluded=CountedFields.of(summary.excluded),
            not_readable=summary.not_readable,
            not_documents=CountedFields.of(summary.not_documents),
        ),
        knowledge=KnowledgeFields(
            valid=len(report.findings) - len(decayed),
            decayed=len(decayed),
            pending=report.pending,
        ),
        decayed=tuple(
            DecayedFields(
                id=finding.id,
                reasons=tuple(
                    ReasonFields(reason=one.reason, unit=one.unit)
                    for one in decay_reasons(finding)
                ),
                cited_in_place=bool(finding.cited_in_place),
            )
            for finding in decayed
        ),
        exposure=report.exposed,
    )
