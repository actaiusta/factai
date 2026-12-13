"""The plan of an observation: what will be sent to the model, worked out without it."""

from collections.abc import Iterable
from dataclasses import dataclass

from factai.config import ModelSettings
from factai.corpus import State, StateReader, structure_fingerprint
from factai.findings import contract
from factai.lenses import Lens

from . import prompt
from .asking import asked
from .budget import OUTPUT_RESERVE, budget_for
from .estimate import tokens
from .identity import Identity, LensUsed, ModelUsed, written_temperature
from .record.model import Step
from .selection import Reading, select


@dataclass(frozen=True)
class Plan:
    """What an observation asks and what it sends: the model has not been called."""

    identity: Identity
    # How the state was read when the plan was made.
    state_structure: str
    steps: tuple[Step, ...]
    readings: tuple[Reading, ...]
    # The texts of the request that are the same whatever is read.
    contract: str
    lens_body: str
    input_part: str
    # As the provider takes it; the identity holds how it is written.
    temperature: float | None

    @property
    def total(self) -> int:
        """The estimated size of the readings, in tokens."""
        return sum(step.size or 0 for step in self.steps if step.reading is not None)


def plan(
    question: str,
    starting_points: Iterable[str],
    *,
    state: State,
    reader: StateReader,
    lens: Lens,
    model: ModelSettings,
) -> Plan:
    """Work out what an observation would send; raise InputRefused or ContextTooSmall."""
    what = asked(question, starting_points, reader)
    contract_text = contract.text()
    input_part = prompt.input_part(what)
    # Each text is estimated alone: the lines between them are not counted.
    instructions = tokens(contract_text) + tokens(lens.body) + tokens(input_part)
    reserve = (
        OUTPUT_RESERVE if model.max_output_tokens is None else model.max_output_tokens
    )
    budget = budget_for(model.context_tokens, instructions, reserve)
    selection = select(what, state, reader, budget.reading)
    identity = Identity(
        state=state.id,
        lens=LensUsed(lens.name, lens.version, lens.fingerprint, contract.VERSION),
        asked=what,
        budget=budget,
        model=ModelUsed(
            model.provider.value,
            model.name,
            written_temperature(model.temperature),
            reserve,
        ),
    )
    return Plan(
        identity=identity,
        state_structure=structure_fingerprint(state),
        steps=selection.steps,
        readings=selection.readings,
        contract=contract_text,
        lens_body=lens.body,
        input_part=input_part,
        temperature=model.temperature,
    )
