# till

A small library to write invoices and charge them through a payment gateway.

## Usage

```python
from till.invoice import Invoice

invoice = Invoice(customer="ACME")
invoice.add_line("Consulting", 3, Money.of("120.00"))
print(invoice.total())
```

Payments go through `till.gateway.Gateway`, which retries a failed charge.
