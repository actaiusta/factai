"""A question asked of the model on the units it starts from, or the plan of it."""

import logging
from dataclasses import dataclass

from factai import knowledge, reading
from factai.config import ModelSettings, load
from factai.corpus import State, StateReader
from factai.findings import ClaimState
from factai.lenses import investigate
from factai.providers import ErrorKind, Provider, ProviderError, key_variable
from factai.reading import Cause, Observation, Status
from factai.store import Archive
from factai.view.report import AskReport, PlanReport

from ..surroundings import Surroundings
from .covering import covering
from .naming import unit_key
from .opening import Opened

_log = logging.getLogger(__name__)


class KeyMissing(Exception):
    """The environment holds no key for the provider of the model."""

    def __init__(self, variable: str, provider: str) -> None:
        super().__init__(variable, provider)
        self.variable = variable
        self.provider = provider


class ModelRefused(Exception):
    """The provider refused the key or the request: no observation is written."""

    def __init__(
        self, kind: ErrorKind, status: int | None, variable: str | None, provider: str
    ) -> None:
        super().__init__(kind, status, variable, provider)
        self.kind = kind
        self.status = status
        self.variable = variable
        self.provider = provider


@dataclass(frozen=True)
class Model:
    settings: ModelSettings
    # None for a plan: nothing is sent.
    provider: Provider | None


@dataclass(frozen=True)
class Failure:
    """Why the provider gave nothing to read, for the message that says what to do."""

    kind: ErrorKind
    # The tokens the service counted and those factai estimated, when it cut the prompt.
    counted: int | None
    estimated: int


@dataclass(frozen=True)
class Answered:
    report: AskReport
    failure: Failure | None


def model_for(
    surroundings: Surroundings, model_option: str | None, *, planning: bool
) -> Model:
    """Return the model the command works with; raise before the state is indexed.

    Raises ConfigurationError, KeyMissing, or AdapterNotInstalled.
    """
    settings = load(
        environment=surroundings.environment,
        home=surroundings.home,
        model_option=model_option,
    ).model()
    if planning:
        return Model(settings, None)
    try:
        provider = surroundings.providers(settings, surroundings.environment)
    except ProviderError as missing:
        if missing.kind is not ErrorKind.AUTH or missing.key_variable is None:
            raise
        raise KeyMissing(missing.key_variable, settings.provider.value) from None
    return Model(settings, provider)


def ask(
    opened: Opened,
    model: Model,
    question: str,
    written: list[str],
    *,
    fresh: bool,
    surroundings: Surroundings,
) -> Answered | PlanReport:
    """Ask the question, show an observation that answers it, or plan it if no provider.

    Raises InputRefused, ContextTooSmall, NoSuchUnit, NotADocument, UnitsAmbiguous,
    ModelRefused.
    """
    state, archive = opened.state, opened.archive
    reader = StateReader(state, archive)
    keys = [unit_key(state, reader, one) for one in written]
    planned = reading.plan(
        question,
        keys,
        state=state,
        reader=reader,
        lens=investigate(),
        model=model.settings,
    )
    _log.info(
        "plan: %d readings, %d tokens of %d",
        len(planned.readings),
        planned.total,
        planned.identity.budget.reading,
    )
    if model.provider is None:
        return PlanReport(planned)
    found = (
        None if fresh else reading.reusable(archive, planned.identity, state, reader)
    )
    if found is not None:
        _log.info("ask: observation %s reused", found.id)
        return Answered(_report(archive, state, reader, found, reused=True), None)
    try:
        observed = reading.observe(
            planned,
            model.provider,
            state=state,
            reader=reader,
            clock=surroundings.clock,
        )
    except ProviderError as refused:
        raise ModelRefused(
            refused.kind,
            refused.status,
            key_variable(model.settings),
            model.settings.provider.value,
        ) from None
    accumulated = knowledge.accumulate(
        archive,
        observed,
        state=state,
        reader=reader,
        created_at=surroundings.now(),
        factai_version=surroundings.version,
    )
    observation = accumulated.observation
    _log.info(
        "ask: observation %s %s%s",
        observation.id,
        observation.status.value,
        "" if observation.cause is None else f" ({observation.cause.value})",
    )
    return Answered(
        _report(archive, state, reader, observation, reused=False),
        _failure(observation),
    )


def _report(
    archive: Archive,
    state: State,
    reader: StateReader,
    observation: Observation,
    *,
    reused: bool,
) -> AskReport:
    standing = knowledge.standing_in(archive, state, reader)
    claims = knowledge.claims_of(archive, standing, observation.id)
    named = dict.fromkeys(
        claim.finding for claim in claims if claim.finding is not None
    )
    found = tuple(
        finding
        for name in named
        if (finding := knowledge.known_finding(archive, standing, reader, name))
        is not None
    )
    unreadable = tuple(
        element
        for element in knowledge.unreadable(archive, standing, of_decayed=True)
        if element.observation == observation.id
    )
    covered = covering(archive, state, reader, observation)
    return AskReport(
        observation=observation,
        reused=reused,
        findings=found,
        pending=tuple(claim for claim in claims if claim.state is ClaimState.PENDING),
        unreadable=unreadable,
        claims=len(claims),
        coverage=covered.counts,
        starting_points_read=covered.starting_points_read,
        observations=standing.observations,
    )


def _failure(observation: Observation) -> Failure | None:
    if (
        observation.status is not Status.INTERRUPTED
        or observation.cause is not Cause.PROVIDER_ERROR
    ):
        return None
    for request in reversed(observation.record.requests):
        if request.error is None:
            continue
        # A reply that came back counted short: the service cut what it was sent.
        cut = (
            request.error is ErrorKind.CONTEXT_OVERFLOW and request.response is not None
        )
        return Failure(
            request.error,
            request.input_tokens if cut else None,
            request.estimated_tokens,
        )
    raise LookupError(
        "an observation the provider interrupted records the failed request"
    )
