"""The reply of the model: one request, and one more at most when the reply cannot be read."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from factai.corpus import text_fingerprint
from factai.findings import contract
from factai.findings.reply import ReplyProblem, ReplyUnreadable, read_reply
from factai.providers import (
    CompletionRequest,
    CompletionResponse,
    ErrorKind,
    FinishReason,
    Message,
    Provider,
    ProviderError,
    Role,
)

from . import prompt
from .estimate import tokens
from .outcome import Cause, Status
from .plan import Plan
from .record.model import (
    CorrectionNotSent,
    Part,
    PartKind,
    Request,
    Source,
    Term,
)

# A new attempt cannot mend these: the command stops, and no observation is written.
_NO_OBSERVATION = (ErrorKind.AUTH, ErrorKind.INVALID_REQUEST)
# The service stopped the reply at a limit: asked again, it would stop there again.
_CUT = (FinishReason.OUTPUT_LIMIT, FinishReason.CONTEXT_LIMIT)


@dataclass(frozen=True)
class Answer:
    """What came of asking the model."""

    requests: tuple[Request, ...]
    not_sent: CorrectionNotSent | None
    status: Status
    cause: Cause | None
    # The replies and the request of correction, by fingerprint.
    texts: Mapping[str, str]


def answer(plan: Plan, provider: Provider, clock: Callable[[], float]) -> Answer:
    """Send the readings of a plan to the model and settle how the observation ended.

    Raises ProviderError when the provider refuses the key or the request itself.
    """
    asking = _Asking(plan, provider, clock)
    system = prompt.message([plan.contract, plan.lens_body])
    user = prompt.message(
        [plan.input_part, *(reading.block for reading in plan.readings)]
    )
    messages = (Message(Role.SYSTEM, system), Message(Role.USER, user))
    parts = (
        Part(Role.SYSTEM.value, PartKind.CONTRACT, text_fingerprint(plan.contract)),
        Part(Role.SYSTEM.value, PartKind.LENS, text_fingerprint(plan.lens_body)),
        Part(Role.USER.value, PartKind.INPUT, text_fingerprint(plan.input_part)),
        *(
            Part(Role.USER.value, PartKind.READING, reading.record.fingerprint)
            for reading in plan.readings
        ),
    )
    estimate = plan.identity.budget.instructions + plan.total
    first = asking.send(messages, parts, estimate)
    if first is None:
        return asking.ended(Status.INTERRUPTED, Cause.PROVIDER_ERROR)
    problem = _problem_of(first.text)
    if problem is None:
        return asking.ended(Status.COMPLETE)
    if first.finish_reason in _CUT:
        return asking.ended(Status.DEGRADED, Cause.TRUNCATED)
    asked_again = prompt.correction(problem.value, contract.schema())
    terms = _terms(first, estimate, asked_again, plan)
    if sum(term.tokens for term in terms) > plan.identity.budget.context:
        # The provider would refuse it after receiving it.
        return asking.ended(
            Status.DEGRADED, Cause.MALFORMED_RESPONSE, CorrectionNotSent(terms)
        )
    second = asking.send(
        (
            *messages,
            Message(Role.ASSISTANT, first.text),
            Message(Role.USER, asking.kept(asked_again)),
        ),
        (
            *parts,
            Part(Role.ASSISTANT.value, PartKind.REPLY, text_fingerprint(first.text)),
            Part(Role.USER.value, PartKind.CORRECTION, text_fingerprint(asked_again)),
        ),
        estimate + tokens(first.text) + tokens(asked_again),
    )
    if second is None:
        return asking.ended(Status.INTERRUPTED, Cause.PROVIDER_ERROR)
    if _problem_of(second.text) is None:
        return asking.ended(Status.COMPLETE)
    if second.finish_reason in _CUT:
        return asking.ended(Status.DEGRADED, Cause.TRUNCATED)
    return asking.ended(Status.DEGRADED, Cause.MALFORMED_RESPONSE)


class _Asking:
    """The requests of one observation, each recorded as it is made."""

    def __init__(
        self, plan: Plan, provider: Provider, clock: Callable[[], float]
    ) -> None:
        self._plan = plan
        self._provider = provider
        self._clock = clock
        self._requests: list[Request] = []
        self._texts: dict[str, str] = {}

    def kept(self, text: str) -> str:
        """Note a text that is sent, to be kept with the record; return it."""
        self._texts[text_fingerprint(text)] = text
        return text

    def send(
        self, messages: tuple[Message, ...], parts: tuple[Part, ...], estimate: int
    ) -> CompletionResponse | None:
        """Make a request; return its reply, or None when there is none to read."""
        model = self._plan.identity.model
        request = CompletionRequest(
            messages=messages,
            max_output_tokens=model.max_output_tokens,
            temperature=self._plan.temperature,
            json_reply=True,
        )
        started = self._clock()
        response = None
        error = None
        try:
            response = self._provider.complete(request)
        except ProviderError as failed:
            if failed.kind in _NO_OBSERVATION:
                raise
            error = failed.kind
        duration_ms = round((self._clock() - started) * 1000)
        if response is not None and _was_cut_by_the_service(response, estimate):
            # The reply is kept, and nothing of it is read: the model answered on a
            # text it did not receive whole.
            error = ErrorKind.CONTEXT_OVERFLOW
        self._requests.append(
            Request(
                parts=parts,
                provider=model.provider,
                model=model.name,
                temperature=model.temperature,
                max_output_tokens=model.max_output_tokens,
                estimated_tokens=estimate,
                input_tokens=None if response is None else response.input_tokens,
                output_tokens=None if response is None else response.output_tokens,
                duration_ms=duration_ms,
                finish_reason=None if response is None else response.finish_reason,
                provider_finish_reason=(
                    None if response is None else response.provider_finish_reason
                ),
                response=(
                    None
                    if response is None
                    else text_fingerprint(self.kept(response.text))
                ),
                error=error,
            )
        )
        return None if error is not None else response

    def ended(
        self,
        status: Status,
        cause: Cause | None = None,
        not_sent: CorrectionNotSent | None = None,
    ) -> Answer:
        return Answer(tuple(self._requests), not_sent, status, cause, self._texts)


def _problem_of(reply: str) -> ReplyProblem | None:
    try:
        read_reply(reply)
    except ReplyUnreadable as unreadable:
        return unreadable.problem
    return None


def _was_cut_by_the_service(response: CompletionResponse, estimate: int) -> bool:
    """Tell whether the service counted less than half of what factai sent.

    Some services drop the start of a prompt longer than their context and answer
    all the same: the units would be recorded as read, and the model never had them.
    """
    counted = response.input_tokens
    return counted is not None and counted * 2 < estimate


def _terms(
    first: CompletionResponse, estimate: int, asked_again: str, plan: Plan
) -> tuple[Term, ...]:
    """Return what a request of correction would take of the context, term by term."""
    sent = (
        Term("input", estimate, Source.ESTIMATE)
        if first.input_tokens is None
        else Term("input", first.input_tokens, Source.PROVIDER)
    )
    replied = (
        Term("output", tokens(first.text), Source.ESTIMATE)
        if first.output_tokens is None
        else Term("output", first.output_tokens, Source.PROVIDER)
    )
    return (
        sent,
        replied,
        Term("correction", tokens(asked_again), Source.ESTIMATE),
        Term("output_reserve", plan.identity.budget.output_reserve, Source.SETTINGS),
    )
