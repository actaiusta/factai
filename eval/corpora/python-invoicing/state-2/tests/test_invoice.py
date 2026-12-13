from till.invoice import Invoice
from till.money import Money


def test_total_adds_vat() -> None:
    invoice = Invoice("ACME")
    invoice.add_line("Consulting", 1, Money.of("100.00"))
    assert invoice.total() == Money.of("122.00")


def test_total_with_discount() -> None:
    invoice = Invoice("ACME", discount_percent=10)
    invoice.add_line("Consulting", 1, Money.of("100.00"))
    assert invoice.total() == Money.of("109.80")
