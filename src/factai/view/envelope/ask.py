"""The fields of `factai ask`: the observation with what its reply left, or the plan."""

from collections import Counter
from datetime import UTC

from factai.reading import Observation, Plan, Reading, Step
from factai.view.ordering import in_order
from factai.view.pending import claims_in_order
from factai.view.report import AskReport

from .objects import JsonObject, claim_json, finding_json, status_json, unreadable_json


def observation_json(observation: Observation) -> JsonObject:
    """The fields of an observation, without its record and its coverage."""
    described = observation.identity.described()
    return {
        "id": observation.id,
        "state": described["state"],
        "lens": described["lens"],
        "input": described["input"],
        "policy": described["policy"],
        "budget": described["budget"],
        "model": described["model"],
        "language": described["language"],
        "run": observation.run,
        "status": status_json(observation),
        "created_at": observation.created_at.astimezone(UTC).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        ),
        "factai_version": observation.factai_version,
    }


def ask_fields(report: AskReport) -> JsonObject:
    """The fields of the envelope this command fills, in the order of the console."""
    return {
        "observation": observation_json(report.observation) | {"reused": report.reused},
        "findings": tuple(
            finding_json(one)
            for one in in_order(report.findings, report.observation.id)
        ),
        "pending": tuple(
            claim_json(claim)
            for claim in claims_in_order(report.pending, report.observations)
        ),
        "unreadable": tuple(unreadable_json(one) for one in report.unreadable),
        "coverage": {
            outcome.value: count for outcome, count in report.coverage.items()
        },
    }


def plan_data(plan: Plan) -> JsonObject:
    described = plan.identity.described()
    return {
        "plan": {
            "lens": described["lens"],
            "input": described["input"],
            "policy": described["policy"],
            "budget": described["budget"],
            "model": described["model"],
            "steps": _plan_steps_json(plan),
            "total": plan.total,
        }
    }


def _plan_steps_json(plan: Plan) -> list[JsonObject]:
    """The steps, each reading with the reserved text it holds, counted by kind."""
    held = {reading.record.number: _reserved_json(reading) for reading in plan.readings}
    return [
        one | {"reserved": None if step.reading is None else held[step.reading]}
        for step, one in zip(plan.steps, steps_json(plan.steps), strict=True)
    ]


def _reserved_json(reading: Reading) -> JsonObject:
    counts = Counter(one.kind.value for one in reading.record.replaced)
    return dict(sorted(counts.items()))


def steps_json(steps: tuple[Step, ...]) -> list[JsonObject]:
    return [
        {
            "start": step.start,
            "outcome": step.outcome.value,
            "reason": step.reason,
            "via": step.via,
            "size": step.size,
            "reading": step.reading,
        }
        for step in steps
    ]
