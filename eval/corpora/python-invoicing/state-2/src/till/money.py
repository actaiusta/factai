"""Amounts of money, kept in cents to avoid rounding errors."""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal


@dataclass(frozen=True)
class Money:
    cents: int
    currency: str = "EUR"

    @classmethod
    def of(cls, amount: str, currency: str = "EUR") -> "Money":
        return cls(round_to_cents(Decimal(amount) * 100), currency)

    def __add__(self, other: "Money") -> "Money":
        if other.currency != self.currency:
            raise ValueError("cannot add amounts in different currencies")
        return Money(self.cents + other.cents, self.currency)

    def times(self, factor: Decimal) -> "Money":
        return Money(round_to_cents(Decimal(self.cents) * factor), self.currency)

    def __str__(self) -> str:
        return f"{self.cents / 100:.2f} {self.currency}"


def round_to_cents(value: Decimal) -> int:
    """Round half up to a whole number of cents."""
    return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
