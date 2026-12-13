"""The `data` of `factai show`: a unit."""

from factai.view.console.show import REPRESENTATION
from factai.view.report import UnitReport
from factai.view.text import text_lines

from .objects import JsonObject


def unit_data(report: UnitReport) -> JsonObject:
    unit, shown = report.unit, report.shown
    text, not_shown = None, 0
    if shown is not None:
        lines = text_lines(shown.text)
        text = shown.text
        if report.most_lines is not None and report.most_lines < len(lines):
            not_shown = len(lines) - report.most_lines
            text = "".join(f"{line}\n" for line in lines[: report.most_lines])
    first_last = None
    if unit.lines is not None:
        first, last = unit.lines
        first_last = str(first) if first == last else f"{first}-{last}"
    return {
        "unit": {
            "key": unit.key,
            "kind": unit.kind.value,
            "subtype": unit.subtype,
            "representation": REPRESENTATION,
            "lines": first_last,
            "fingerprint": None if shown is None else shown.fingerprint,
            "tokens": None if shown is None else report.tokens,
            "outcome": report.outcome,
            "reason": report.reason,
            "text": text,
            "lines_not_shown": not_shown,
        }
    }
