"""The identity of an observation: what was asked, of which state, of which model, and how."""

import json
from dataclasses import dataclass
from decimal import Decimal

from factai.corpus import canonical_text, derived_identifier, fingerprint_of

from .asking import Asked
from .budget import Budget

LANGUAGE = "en"
_PREFIX = "O-"
_KIND = "question"
_ASKED_BY = "user"
# Written whole: a later version that gives a value to an axis reads these rightly.
_SCOPE = {"purpose": "any", "origin": "any", "lifecycle": "any"}
# The one policy of this version: the starting points are read, and nothing else.
_POLICY = {
    "name": "direct",
    "reading_turns": 0,
    "requests_per_turn": 0,
    "verification_turns": 0,
}


@dataclass(frozen=True)
class LensUsed:
    name: str
    version: str
    fingerprint: str
    # The version of the response contract the model was given.
    contract: int


@dataclass(frozen=True)
class ModelUsed:
    provider: str
    name: str
    # As a decimal text; None when no temperature was asked of the provider.
    temperature: str | None
    max_output_tokens: int


class IdentityUnreadable(Exception):
    """What the archive keeps as the identity of an observation is not one."""


@dataclass(frozen=True)
class Identity:
    """What makes two observations the same question to the same model on the same text."""

    state: str
    lens: LensUsed
    asked: Asked
    budget: Budget
    model: ModelUsed

    @property
    def input_kind(self) -> str:
        return _KIND

    def described(self) -> dict[str, object]:
        """Return the object the identity is the fingerprint of."""
        return {
            "state": self.state,
            "lens": {
                "name": self.lens.name,
                "version": self.lens.version,
                "fingerprint": self.lens.fingerprint,
                "contract": self.lens.contract,
            },
            "input": {
                "kind": _KIND,
                "question": self.asked.question,
                "from": list(self.asked.starting_points),
                "scope": dict(_SCOPE),
                "dimensions": [],
                "asked_by": _ASKED_BY,
            },
            "policy": dict(_POLICY),
            "budget": {
                "reading": self.budget.reading,
                "context": self.budget.context,
                "instructions": self.budget.instructions,
                "output_reserve": self.budget.output_reserve,
                "quota_permille": self.budget.quota_permille,
            },
            "model": {
                "provider": self.model.provider,
                "name": self.model.name,
                "temperature": self.model.temperature,
                "max_output_tokens": self.model.max_output_tokens,
            },
            "language": LANGUAGE,
        }

    def written(self) -> str:
        """Return the identity in the one way it is written."""
        return canonical_text(self.described())

    @property
    def fingerprint(self) -> str:
        return fingerprint_of(self.described())


def observation_id(identity: Identity, run: int) -> str:
    """Return the identifier of a run: the first one does not name its run."""
    described = identity.described()
    if run > 1:
        described["run"] = run
    return derived_identifier(_PREFIX, described)


def written_temperature(temperature: float | None) -> str | None:
    """Return a temperature as a decimal text without needless zeros: 0, 0.2."""
    if temperature is None:
        return None
    # Through the shortest text that gives the number back, never an exponent.
    text = format(Decimal(repr(temperature)), "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text


def read_identity(written: str) -> Identity:
    """Read an identity back from the way it is written; raise IdentityUnreadable."""
    try:
        described = json.loads(written)
        lens, asked, budget, model = (
            described["lens"],
            described["input"],
            described["budget"],
            described["model"],
        )
        temperature = model["temperature"]
        identity = Identity(
            state=_text(described["state"]),
            lens=LensUsed(
                _text(lens["name"]),
                _text(lens["version"]),
                _text(lens["fingerprint"]),
                _whole(lens["contract"]),
            ),
            asked=Asked(
                _text(asked["question"]), tuple(_text(key) for key in asked["from"])
            ),
            budget=Budget(
                _whole(budget["reading"]),
                _whole(budget["context"]),
                _whole(budget["instructions"]),
                _whole(budget["output_reserve"]),
                _whole(budget["quota_permille"]),
            ),
            model=ModelUsed(
                _text(model["provider"]),
                _text(model["name"]),
                None if temperature is None else _text(temperature),
                _whole(model["max_output_tokens"]),
            ),
        )
        same = identity.written() == written
    except (ValueError, KeyError, TypeError, RecursionError):
        # Not chained: the error may hold the question.
        raise IdentityUnreadable from None
    if not same:
        # Written by a version that says more or other things than this one reads.
        raise IdentityUnreadable
    return identity


def _text(value: object) -> str:
    if type(value) is not str:
        raise TypeError("not a text")
    return value


def _whole(value: object) -> int:
    if type(value) is not int:
        raise TypeError("not a whole number")
    return value
