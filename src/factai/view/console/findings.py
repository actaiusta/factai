"""`factai findings` in the console: the observations and their findings, those that decayed,
the claims waiting."""

from collections.abc import Mapping

from factai.findings import Need, NeedKind
from factai.knowledge import KnownUnreadable, Withheld
from factai.reading import Status
from factai.view.names import claim_name, shortest_names
from factai.view.observations import ShownObservation, shown_observations
from factai.view.ordering import in_order
from factai.view.pending import need_object_written, pending_groups
from factai.view.report import FindingsForm, FindingsReport, FindingsView
from factai.view.text import minute_written, started

from .ask import asked_lines
from .finding_block import WITHHELD, anchor_column, finding_blocks, seen_lines
from .lines import Line, Piece, Style, labelled
from .observation_lines import answers_line, observation_line, outcome_written

_ITEM = "  "


def findings_lines(report: FindingsReport) -> tuple[Line, ...]:
    names = dict(
        shortest_names([*report.observations, *(one.id for one in report.findings)])
    )
    if report.view is FindingsView.PENDING:
        return _pending(report, names)
    if report.view is FindingsView.DECAYED:
        decayed = in_order(tuple(one for one in report.findings if not one.valid))
        if not decayed:
            return ((Piece("No decayed finding in this state."),),)
        return tuple(finding_blocks(decayed, names, decayed=True))
    if report.form is FindingsForm.ONE:
        return _one(report, names)
    shown = shown_observations(
        report.valid, report.valid, report.findings, report.waiting_claims
    )
    if not shown:
        return (_NONE, *_counts(report))
    if report.form is FindingsForm.ALL:
        return _every(report, shown, names)
    return (*_index(shown, names), *_counts(report))


_NONE: Line = (Piece("No valid observation in this state."),)
# Between two columns of the index.
_COLUMNS = "   "


def _index(shown: tuple[ShownObservation, ...], names: Mapping[str, str]) -> list[Line]:
    """A row for each observation: its name, when it was made, its counts, its question."""
    counts = [_counted(one) for one in shown]
    name_width = max(len(names[one.name]) for one in shown)
    counts_width = max(len(one) for one in counts)
    return [
        (
            Piece(names[one.name], Style.NAME),
            Piece(" " * (name_width - len(names[one.name])) + _COLUMNS),
            Piece(minute_written(one.known.observation.created_at) + _COLUMNS),
            Piece(said.ljust(counts_width) + _COLUMNS),
            Piece(f'"{started(one.known.observation.identity.asked.question)}"'),
        )
        for one, said in zip(shown, counts, strict=True)
    ]


def _counted(one: ShownObservation) -> str:
    said = f"new {len(one.new)} · known {len(one.findings) - len(one.new)}"
    if one.pending:
        said += f" · pending {one.pending}"
    if one.unanswered is not None:
        said += " · no answer"
    observation = one.known.observation
    if observation.status is not Status.COMPLETE:
        # Without it, an observation stopped before the model was asked reads as a
        # question that gave no facts.
        said += f" · {outcome_written(observation)}"
    return said


def _one(report: FindingsReport, names: Mapping[str, str]) -> tuple[Line, ...]:
    if report.chosen is None:
        return (_NONE,)
    (one,) = shown_observations(
        report.valid, (report.chosen,), report.findings, report.waiting_claims
    )
    lines = _head(one, names)
    lines.extend(
        finding_blocks(
            one.findings, names, observation=one.name, order=report.observations
        )
    )
    lines.extend(_ending(one))
    if one.decayed and not one.known.validity.valid:
        lines.append(
            labelled(
                "Decayed",
                Piece(str(one.decayed)),
                Piece(" · factai findings --decayed", Style.QUIET),
            )
        )
    return tuple(lines)


def _every(
    report: FindingsReport,
    shown: tuple[ShownObservation, ...],
    names: Mapping[str, str],
) -> tuple[Line, ...]:
    """Every observation: a finding whole under the first that holds it, named under the others."""
    whole = {finding: one.name for one in shown for finding in one.new}
    column = anchor_column(
        [finding for one in shown for finding in one.findings if finding.id in one.new]
    )
    lines: list[Line] = []
    for one in shown:
        if lines:
            lines.append(())
        lines.extend(_head(one, names))
        for finding in one.findings:
            if finding.id in one.new:
                lines.extend(
                    finding_blocks(
                        [finding],
                        names,
                        observation=one.name,
                        order=report.observations,
                        column=column,
                    )
                )
            else:
                lines.extend(seen_lines(finding, names, one.name, whole[finding.id]))
        lines.extend(_ending(one))
    return (*lines, (), *_counts(report))


def _head(one: ShownObservation, names: Mapping[str, str]) -> list[Line]:
    identity = one.known.observation.identity
    return [
        observation_line(one.known, names),
        *asked_lines(identity.asked.question, identity.asked.starting_points),
        (),
    ]


def _ending(one: ShownObservation) -> list[Line]:
    lines: list[Line] = []
    if not one.findings and not one.pending:
        lines.append((Piece("No finding."),))
    if one.pending:
        lines.append(labelled("Pending", Piece(str(one.pending))))
    if one.unanswered is not None:
        lines.append(answers_line(one.unanswered))
    return lines


def _counts(report: FindingsReport) -> list[Line]:
    decayed = sum(not one.valid for one in report.findings)
    return [
        labelled(
            "Decayed",
            Piece(str(decayed)),
            Piece(" · factai findings --decayed", Style.QUIET),
        ),
        labelled(
            "Pending",
            Piece(str(report.waiting)),
            Piece(" · factai findings --pending", Style.QUIET),
        ),
    ]


def _pending(report: FindingsReport, names: Mapping[str, str]) -> tuple[Line, ...]:
    lines: list[Line] = []
    for need, members in pending_groups(report.pending, report.observations):
        lines.append(need_header(need))
        for claim in members:
            name = claim_name(claim.number, claim.observation, names)
            lines.extend(
                _item(
                    name,
                    claim.statement,
                    f"{names[claim.observation]} · {report.lenses[claim.observation]} · ",
                    claim.validity.valid,
                )
            )
    if report.every and report.unreadable:
        lines.append((Piece("unreadable", Style.KEYWORD),))
        for element in report.unreadable:
            lines.extend(_unreadable(element, names))
    count = len({claim.id for claim in report.pending})
    lines.append((Piece(f"{count} pending {'claim' if count == 1 else 'claims'}"),))
    return tuple(lines)


def need_header(need: Need) -> Line:
    """The need and its object; for a unit to show, as the newest claim of the group saw it."""
    pieces = [Piece(need.kind.value, Style.KEYWORD)]
    target = need_object_written(need)
    if need.kind is NeedKind.SHOW:
        pieces.append(Piece(f" {target}", Style.PLACE))
        if need.size is not None:
            pieces.append(Piece(f" · ~{need.size:,} tokens"))
        if need.fits is False:
            pieces.append(Piece(" · over budget", Style.WARNING))
    elif target:
        pieces.append(Piece(f" {target}"))
    return tuple(pieces)


def _item(name: str, text: str | Withheld, below: str, valid: bool) -> list[Line]:
    """Two lines: a name with the start of its text, then where it comes from and how it stands."""
    shown = WITHHELD if isinstance(text, Withheld) else f'"{started(text)}"'
    standing = "observation valid" if valid else "observation decayed"
    return [
        (Piece(_ITEM), Piece(name, Style.NAME), Piece(f"  {shown}")),
        (
            Piece(" " * (len(_ITEM) + len(name) + 2) + below),
            Piece(standing, Style.KEYWORD),
        ),
    ]


def _unreadable(element: KnownUnreadable, names: Mapping[str, str]) -> list[Line]:
    which = "reply" if element.number == 0 else f"#{element.number}"
    return _item(
        f"{names[element.observation]} {which}",
        element.text,
        "",
        element.validity.valid,
    )
