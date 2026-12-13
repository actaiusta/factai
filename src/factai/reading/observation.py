"""An observation: the readings of a plan sent to the model, and all that is recorded of it."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from types import MappingProxyType

from factai.corpus import State, StateReader, text_fingerprint
from factai.providers import Provider

from .answering import answer
from .coverage import coverage
from .identity import Identity
from .outcome import Cause, Status
from .plan import Plan
from .record.model import Outcome, Record


@dataclass(frozen=True)
class Observed:
    """An observation that was made and is not in the archive yet."""

    identity: Identity
    state_structure: str
    status: Status
    cause: Cause | None
    record: Record
    # Every text sent to the model or received from it, by fingerprint.
    texts: Mapping[str, str]


def observe(
    plan: Plan,
    provider: Provider,
    *,
    state: State,
    reader: StateReader,
    clock: Callable[[], float],
) -> Observed:
    """Make the observation of a plan; the model is called only if something is read.

    ``clock`` gives seconds that only go forward: the time of each request is taken
    with it. Raises ProviderError when the provider refuses the key or the request.
    """
    readings = tuple(reading.record for reading in plan.readings)
    if not plan.readings:
        skipped = any(step.outcome is Outcome.NOT_READ_BUDGET for step in plan.steps)
        status, cause = (
            (Status.INTERRUPTED, Cause.BUDGET)
            if skipped
            else (Status.DEGRADED, Cause.NOTHING_TO_READ)
        )
        covered = coverage(plan.steps, readings, state, reader, answered=False)
        record = Record(plan.steps, (), (), None, covered)
        return Observed(
            plan.identity,
            plan.state_structure,
            status,
            cause,
            record,
            MappingProxyType({}),
        )
    replied = answer(plan, provider, clock)
    covered = coverage(
        plan.steps,
        readings,
        state,
        reader,
        answered=replied.cause is not Cause.PROVIDER_ERROR,
    )
    texts = {
        text_fingerprint(text): text
        for text in (plan.contract, plan.lens_body, plan.input_part)
    }
    texts.update(
        (reading.record.fingerprint, reading.text) for reading in plan.readings
    )
    texts.update(replied.texts)
    record = Record(plan.steps, readings, replied.requests, replied.not_sent, covered)
    return Observed(
        plan.identity,
        plan.state_structure,
        replied.status,
        replied.cause,
        record,
        MappingProxyType(texts),
    )
