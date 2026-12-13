"""An invoice: lines, a discount and the total with VAT."""

from dataclasses import dataclass, field
from decimal import Decimal

from .money import Money


@dataclass
class Line:
    description: str
    quantity: int
    price: Money

    def amount(self) -> Money:
        return self.price.times(Decimal(self.quantity))


@dataclass
class Invoice:
    customer: str
    lines: list[Line] = field(default_factory=list)
    discount_percent: int = 0

    def add_line(self, description: str, quantity: int, price: Money) -> None:
        self.lines.append(Line(description, quantity, price))

    def subtotal(self) -> Money:
        total = Money(0)
        for line in self.lines:
            amount = line.amount()
            if self.discount_percent:
                amount = amount.times(Decimal(100 - self.discount_percent) / 100)
            total = total + amount
        return total

    def total(self) -> Money:
        """The subtotal with the discount, plus VAT at 22%."""
        discounted = self.subtotal()
        if self.discount_percent:
            discounted = discounted.times(Decimal(100 - self.discount_percent) / 100)
        return discounted.times(Decimal("1.22"))
