"""The envelope of each command."""

from collections.abc import Sequence

from factai.corpus import State
from factai.knowledge import ObservationRemoval
from factai.view.console.removal import ArchiveToRemove
from factai.view.report import (
    AnchorReport,
    AskReport,
    FindingsReport,
    MapReport,
    PlanReport,
    StatusReport,
    UnitReport,
    WhyReport,
)

from .ask import ask_fields, plan_data
from .findings import findings_fields
from .model import Envelope, StateFields, StatusFields
from .removal import observation_removal_data, removal_data
from .show import unit_data
from .state_map import map_data
from .status import status_data
from .why import anchor_data, why_fields


def status_envelope(report: StatusReport) -> Envelope:
    return Envelope(
        command="status", state=StateFields.of(report.state), data=status_data(report)
    )


def show_envelope(state: State, report: UnitReport) -> Envelope:
    return Envelope(command="show", state=StateFields.of(state), data=unit_data(report))


def map_envelope(state: State, report: MapReport) -> Envelope:
    return Envelope(command="map", state=StateFields.of(state), data=map_data(report))


def findings_envelope(state: State, report: FindingsReport) -> Envelope:
    return Envelope(
        command="findings", state=StateFields.of(state), **findings_fields(report)
    )


def ask_envelope(state: State, report: AskReport) -> Envelope:
    observation = report.observation
    return Envelope(
        command="ask",
        state=StateFields.of(state),
        status=StatusFields(
            code=observation.status.value,
            cause=None if observation.cause is None else observation.cause.value,
        ),
        **ask_fields(report),
    )


def plan_envelope(state: State, report: PlanReport) -> Envelope:
    # Nothing was observed: the plan has no status.
    return Envelope(
        command="ask",
        state=StateFields.of(state),
        status=None,
        data=plan_data(report.plan),
    )


def why_envelope(state: State, report: WhyReport | AnchorReport) -> Envelope:
    if isinstance(report, AnchorReport):
        return Envelope(
            command="why", state=StateFields.of(state), data=anchor_data(report)
        )
    return Envelope(command="why", state=StateFields.of(state), **why_fields(report))


def rm_envelope(archives: Sequence[ArchiveToRemove]) -> Envelope:
    # The state is not indexed: removing does not read it.
    return Envelope(command="rm", state=None, data=removal_data(archives))


def rm_observation_envelope(removal: ObservationRemoval | None) -> Envelope:
    return Envelope(command="rm", state=None, data=observation_removal_data(removal))
