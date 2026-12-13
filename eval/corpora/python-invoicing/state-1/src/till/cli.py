"""The command line: print the total of an invoice written as a CSV file."""

import argparse
import csv

from .invoice import Invoice
from .money import Money


def main() -> None:
    parser = argparse.ArgumentParser(prog="till")
    parser.add_argument("lines", help="a CSV file: description, quantity, price")
    parser.add_argument("--customer", default="unknown")
    parser.add_argument("--discount", type=int, default=0)
    arguments = parser.parse_args()
    invoice = Invoice(arguments.customer, discount_percent=arguments.discount)
    with open(arguments.lines, newline="") as handle:
        for description, quantity, price in csv.reader(handle):
            invoice.add_line(description, int(quantity), Money.of(price))
    print(invoice.total())
