"""The lines `factai-dev replay` writes for a person."""

from collections.abc import Iterable, Mapping

from factai.corpus import canonical_text
from factai.view.console import Line, Piece, Style
from factai.view.console.lines import labelled
from factai.view.names import shortest_names
from factai.view.text import shortened

from ..common import counted
from .counts import Compared, Counts, Outcome, ReplayReport
from .differences import ABSENT

_WITHHELD = "(text withheld: recorded with earlier protection rules)"
# The states in the order a person reads them; any other after, by name.
_STATES = ("anchored", "pending", "rejected", "unreadable", "unreadable_reply")
_OUTCOMES = {
    Outcome.IDENTICAL: ("identical", "identical"),
    Outcome.DIFFERS: ("differs", "differ"),
    Outcome.READ_OTHERWISE: ("read otherwise", "read otherwise"),
}


def replay_lines(report: ReplayReport) -> list[Line]:
    shown = shortest_names(report.names)
    lines: list[Line] = [
        labelled(
            "Replay",
            Piece(
                f"from answers · {counted(report.totals.observations, 'observation')}"
                f" · {_outcomes(report.totals.outcomes)}"
            ),
        )
    ]
    for one in report.observations:
        if not isinstance(one, Compared):
            lines.append(
                labelled(
                    shown[one.name],
                    Piece("read otherwise: not replayed", Style.WARNING),
                )
            )
        elif not one.changes:
            lines.append(
                labelled(
                    shown[one.name],
                    Piece(f"identical · {counted(one.elements, 'element')}"),
                )
            )
        else:
            lines.append(
                labelled(
                    shown[one.name],
                    Piece(
                        f"{len(one.differing)} of {counted(one.elements, 'element')}"
                        " differ: "
                        + ", ".join(str(number) for number in one.differing),
                        Style.WARNING,
                    ),
                )
            )
            lines.extend(_change_lines(one))
    if report.compared:
        lines.extend(_total_lines(report))
    return lines


def _outcomes(outcomes: Mapping[Outcome, int]) -> str:
    return " · ".join(
        f"{count} {_OUTCOMES[outcome][0 if count == 1 else 1]}"
        for outcome, count in outcomes.items()
        if count
    )


def _change_lines(compared: Compared) -> Iterable[Line]:
    width = max(len(str(change.element)) for change in compared.changes)
    path_width = max(len(_path(change.path)) for change in compared.changes)
    previous = None
    for change in compared.changes:
        element = str(change.element) if change.element != previous else ""
        previous = change.element
        start = f"  {element:>{width}}  {_path(change.path):<{path_width}}  "
        if not compared.texts_shown:
            yield (Piece(start), Piece(_WITHHELD, Style.QUIET))
            continue
        yield (
            Piece(start),
            Piece(_value(change.recorded)),
            Piece(" → "),
            Piece(_value(change.replayed)),
        )


def _total_lines(report: ReplayReport) -> list[Line]:
    totals = report.totals
    states = sorted(_names(totals.claims), key=_state_order)
    lines = [labelled("Claims", Piece(_moved(totals.claims, states)))]
    if totals.transitions:
        lines.append(
            labelled(
                "Changes",
                Piece(
                    " · ".join(
                        f"{before} → {after} {count}"
                        for (before, after), count in sorted(totals.transitions.items())
                    ),
                    Style.WARNING,
                ),
            )
        )
    needs = sorted(_names(totals.needs))
    if needs:
        lines.append(labelled("Needs", Piece(_moved(totals.needs, needs))))
    lines.append(
        labelled(
            "Findings",
            Piece(
                f"lost {totals.lost} · gained {totals.gained}"
                f" · unchanged {totals.unchanged}"
            ),
        )
    )
    return lines


def _names(counts: Counts) -> set[str]:
    return counts.recorded.keys() | counts.replayed.keys()


def _moved(counts: Counts, names: Iterable[str]) -> str:
    """Each name with its count as recorded and as replayed, in the order given."""
    return " · ".join(
        f"{name} {counts.recorded.get(name, 0)} → {counts.replayed.get(name, 0)}"
        for name in names
    )


def _path(path: str) -> str:
    return path or "(whole element)"


def _value(value: object) -> str:
    return "—" if value is ABSENT else shortened(canonical_text(value))


def _state_order(state: str) -> tuple[int, str]:
    return (_STATES.index(state) if state in _STATES else len(_STATES), state)
