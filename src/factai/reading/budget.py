"""The budget of an observation: how much text may be sent, worked out before reading."""

from dataclasses import dataclass

# What is left for the reply when the settings of the model give no limit of their own.
OUTPUT_RESERVE = 6000
# The share of the context given to the readings: the rest is for the reply, for a
# request of correction and for the error of the estimate.
QUOTA_PERMILLE = 600


@dataclass(frozen=True)
class Budget:
    """The numbers the readings were chosen with, in tokens."""

    reading: int
    context: int
    instructions: int
    output_reserve: int
    quota_permille: int = QUOTA_PERMILLE


class ContextTooSmall(Exception):
    """The context of the model does not hold the instructions and the reply."""

    def __init__(self, context: int, instructions: int, output_reserve: int) -> None:
        super().__init__(context, instructions, output_reserve)
        self.context = context
        self.instructions = instructions
        self.output_reserve = output_reserve


def budget_for(context: int, instructions: int, output_reserve: int) -> Budget:
    """Return the budget of an observation; raise ContextTooSmall if nothing can be read."""
    reading = (context - instructions - output_reserve) * QUOTA_PERMILLE // 1000
    if reading <= 0:
        raise ContextTooSmall(context, instructions, output_reserve)
    return Budget(reading, context, instructions, output_reserve)
