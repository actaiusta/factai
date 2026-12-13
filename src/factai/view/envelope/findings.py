"""The fields of `factai findings`: the findings shown, the observations, the claims waiting,
the unreadable elements."""

from datetime import UTC

from factai.knowledge import KnownFinding
from factai.view.observations import ShownObservation, shown_observations
from factai.view.ordering import in_order
from factai.view.pending import claims_in_order
from factai.view.report import FindingsForm, FindingsReport, FindingsView

from .objects import JsonObject, claim_json, finding_json, status_json, unreadable_json


def findings_fields(report: FindingsReport) -> JsonObject:
    """The fields of the envelope this command fills, in the order of the console."""
    valid = tuple(one for one in report.findings if one.valid)
    decayed = in_order(tuple(one for one in report.findings if not one.valid))
    shown: tuple[ShownObservation, ...] = ()
    written: tuple[KnownFinding, ...] = ()
    if report.view is FindingsView.DECAYED:
        written = decayed
    elif report.view is FindingsView.VALID:
        shown = _shown(report)
        if report.form is FindingsForm.ONE:
            written = tuple(finding for one in shown for finding in one.findings)
        elif report.form is FindingsForm.ALL:
            written = tuple(
                finding
                for one in shown
                for finding in one.findings
                if finding.id in one.new
            )
    pending = []
    if report.view is FindingsView.PENDING:
        pending = [
            claim_json(claim)
            for claim in claims_in_order(report.pending, report.observations)
        ]
    return {
        "findings": tuple(finding_json(one) for one in written),
        "pending": tuple(pending),
        "unreadable": tuple(unreadable_json(one) for one in report.unreadable)
        if report.every and report.view is FindingsView.PENDING
        else (),
        "data": {
            "valid": len(valid),
            "decayed": len(decayed),
            "pending": report.waiting,
            "observations": tuple(_observation_json(one) for one in shown),
        },
    }


def _shown(report: FindingsReport) -> tuple[ShownObservation, ...]:
    if report.form is FindingsForm.ONE:
        chosen = () if report.chosen is None else (report.chosen,)
        return shown_observations(
            report.valid, chosen, report.findings, report.waiting_claims
        )
    return shown_observations(
        report.valid, report.valid, report.findings, report.waiting_claims
    )


def _observation_json(one: ShownObservation) -> JsonObject:
    observation = one.known.observation
    return {
        "id": observation.id,
        "created_at": observation.created_at.astimezone(UTC).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        ),
        "valid": one.known.validity.valid,
        "status": status_json(observation),
        "question": observation.identity.asked.question,
        "from": observation.identity.asked.starting_points,
        "new": len(one.new),
        "known": len(one.findings) - len(one.new),
        "pending": one.pending,
        "answered": one.unanswered is None,
        "findings": tuple(finding.id for finding in one.findings),
    }
