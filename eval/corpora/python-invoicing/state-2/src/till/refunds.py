"""Refunds of a charge, whole or in part."""

from .gateway import Gateway
from .money import Money


def refund(gateway: Gateway, charge_id: str, amount: Money) -> str:
    """Refund part or all of a charge; return the id of the refund."""
    if amount.cents <= 0:
        raise ValueError("a refund must be positive")
    return gateway._send({"refund": charge_id, "amount": amount.cents})
