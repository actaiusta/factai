"""The lines that say which observation is shown, and whether it was answered."""

from collections.abc import Mapping

from factai.knowledge import KnownObservation
from factai.reading import Cause, Observation
from factai.view.observations import Unanswered
from factai.view.text import minute_written

from .lines import Line, Piece, Style, labelled


def observation_line(known: KnownObservation, names: Mapping[str, str]) -> Line:
    """`Observation <name> · <moment> · <whether it holds> · <outcome>`, as `why` and `findings` write it."""
    observation = known.observation
    outcome = outcome_written(observation)
    standing = "observation valid" if known.validity.valid else "observation decayed"
    return (
        Piece("Observation ", Style.LABEL),
        Piece(names[observation.id], Style.NAME),
        Piece(f" · {minute_written(observation.created_at)} · "),
        Piece(standing, Style.KEYWORD),
        Piece(f" · {outcome}"),
    )


def outcome_written(observation: Observation) -> str:
    """The outcome with its cause: `complete`, `interrupted (budget)`."""
    if observation.cause is None:
        return observation.status.value
    return f"{observation.status.value} ({observation.cause.value})"


def cause_written(observation: Observation) -> str:
    """The cause of an outcome, with the error of the provider when it is one."""
    if observation.cause is None:
        return ""
    written = observation.cause.value
    if observation.cause is Cause.PROVIDER_ERROR:
        failed = [one.error for one in observation.record.requests if one.error]
        if failed:
            # Recorded with the request, and said by no other line once ask is over.
            written += f": {failed[-1].value}"
    return written


def answers_line(missing: Unanswered) -> Line:
    """Why no finding answers: claims without pertinence, answers still waiting, or none."""
    if missing.unmarked:
        plural = "s" if missing.unmarked > 1 else ""
        said = f"not marked · {missing.unmarked} claim{plural} without pertinence"
    elif missing.pending:
        said = f"0 anchored · {missing.pending} pending · factai findings --pending"
    else:
        said = "0 · the model marked no claim as an answer to the question"
    return labelled("Answers", Piece(said))
