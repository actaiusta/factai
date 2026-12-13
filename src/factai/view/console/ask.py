"""`factai ask` in the console: what was asked, the findings, what was read and what waits."""

from collections import Counter
from collections.abc import Mapping

from factai.corpus import without_source
from factai.findings import NeedKind
from factai.knowledge import Withheld
from factai.reading import (
    Cause,
    CoverageOutcome,
    Outcome,
    Plan,
    Reading,
    Status,
    Step,
)
from factai.view.names import shortest_names
from factai.view.observations import unanswered
from factai.view.ordering import in_order
from factai.view.pending import need_object_written, pending_groups
from factai.view.report import AskReport, PlanReport
from factai.view.text import minute_written, shortened, started

from .finding_block import WITHHELD, finding_blocks
from .lines import Line, Piece, Style, indented, joined, labelled
from .observation_lines import answers_line, cause_written

# What the coverage line names after the units read, when there are any.
_OTHER_OUTCOMES = (
    (CoverageOutcome.NOT_READ_BUDGET, "not read (budget)"),
    (CoverageOutcome.UNAVAILABLE, "unavailable (reserved)"),
    (CoverageOutcome.NEVER_SHOWN, "never shown"),
    (CoverageOutcome.EXCLUDED, "excluded"),
)
# A reading's number takes this room, two spaces before and after included.
_NUMBER_WIDTH = 6


def ask_lines(report: AskReport) -> tuple[Line, ...]:
    observation = report.observation
    identity = observation.identity
    names = dict(
        shortest_names([*report.observations, *(one.id for one in report.findings)])
    )
    header = [
        Piece("factai ask · "),
        Piece(names[observation.id], Style.NAME),
        Piece(
            f" · state {identity.state[:12]} · {_described(identity.lens.name, identity.lens.version)}"
            f" · {_read(observation.record.steps):,}/{identity.budget.reading:,} tokens"
            f" · {identity.model.provider}:{identity.model.name}"
        ),
    ]
    if report.reused:
        header.append(
            Piece(f" · reused {minute_written(observation.created_at)}", Style.KEYWORD)
        )
    lines: list[Line] = [
        tuple(header),
        *asked_lines(identity.asked.question, identity.asked.starting_points),
        (),
    ]
    blocks = finding_blocks(
        in_order(report.findings, observation.id),
        names,
        observation=observation.id,
        order=report.observations,
    )
    if blocks:
        lines.extend([*blocks, ()])
    lines.append(_coverage(report))
    left_out = tuple(
        step
        for step in observation.record.steps
        if step.outcome is Outcome.NOT_READ_BUDGET
    )
    if left_out:
        # Which starting point did not fit, and by how much: the budget is in the heading.
        rows = step_rows(left_out, prefix="", number_width=0)
        lines.extend((*indented(), *row) for row in rows)
    if report.pending:
        lines.append(_pending(report))
    if report.unreadable:
        lines.append(labelled("Unreadable", Piece(str(len(report.unreadable)))))
    missing = unanswered(
        observation.id, observation.status, report.findings, report.pending
    )
    if missing is not None:
        lines.append(answers_line(missing))
    if observation.status is not Status.COMPLETE:
        lines.append(labelled("Status", _status(report)))
    return tuple(lines)


def plan_lines(report: PlanReport) -> tuple[Line, ...]:
    plan = report.plan
    identity = plan.identity
    budget = identity.budget
    lines: list[Line] = [
        labelled(
            "Plan",
            Piece(
                f"{_described(identity.lens.name, identity.lens.version)}"
                f" · {identity.model.provider}:{identity.model.name}"
            ),
        ),
        labelled("State", Piece(identity.state[:12])),
        *asked_lines(identity.asked.question, identity.asked.starting_points),
        labelled(
            "Budget",
            Piece(
                f"reading {budget.reading:,} tokens (context {budget.context:,}"
                f" − instructions {budget.instructions:,}"
                f" − output {budget.output_reserve:,})"
                f" × {budget.quota_permille / 1000:g} · local estimate"
            ),
        ),
        *_steps(plan),
        labelled("Total", Piece(f"{plan.total:,} tokens of {budget.reading:,}")),
        (Piece("Nothing sent.", Style.QUIET),),
    ]
    return tuple(lines)


def _described(lens: str, version: str) -> str:
    return f"lens {lens} {version} · input question · policy direct"


def _read(steps: tuple[Step, ...]) -> int:
    """The estimated size of the readings sent, in tokens."""
    return sum(step.size or 0 for step in steps if step.reading is not None)


def asked_lines(question: str, starting_points: tuple[str, ...]) -> list[Line]:
    """The question and where it starts from, as `ask` and `why` write them."""
    return [
        labelled("Question", Piece(shortened(question))),
        labelled(
            "From",
            *joined(
                (Piece(without_source(key), Style.PLACE),) for key in starting_points
            ),
        ),
    ]


def _steps(plan: Plan) -> list[Line]:
    """The rows of the starting points; a reading adds the reserved text it holds."""
    held = {
        reading.record.number: _reserved_written(reading) for reading in plan.readings
    }
    rows = step_rows(plan.steps, prefix="  ", number_width=_NUMBER_WIDTH - 2)
    return [
        row
        if step.reading is None or not held[step.reading]
        else (*row, Piece(f" · reserved: {held[step.reading]}", Style.KEYWORD))
        for step, row in zip(plan.steps, rows, strict=True)
    ]


def _reserved_written(reading: Reading) -> str:
    """The kinds of reserved text a reading holds, each with how many: empty for none."""
    counts = Counter(one.kind.label for one in reading.record.replaced)
    return ", ".join(f"{label} ×{count}" for label, count in sorted(counts.items()))


def step_rows(steps: tuple[Step, ...], *, prefix: str, number_width: int) -> list[Line]:
    """A row for each starting point: its reading and size, or why it was not read.

    Each row starts with ``prefix``, then the number of its reading in its width.
    """
    keys = [without_source(step.start) for step in steps]
    width = max(len(key) for key in keys) + 2
    numbers = {step.start: step.reading for step in steps if step.reading is not None}
    lines: list[Line] = []
    for step, key in zip(steps, keys, strict=True):
        if step.reading is not None:
            lines.append(
                (
                    Piece(prefix + f"R{step.reading}".ljust(number_width), Style.NAME),
                    Piece(key.ljust(width), Style.PLACE),
                    Piece(f"{step.size or 0:,} tokens"),
                )
            )
            continue
        lines.append(
            (
                Piece(prefix + " " * number_width),
                Piece(key.ljust(width), Style.PLACE),
                Piece(_not_read(step, numbers), Style.KEYWORD),
            )
        )
    return lines


def _not_read(step: Step, numbers: Mapping[str, int]) -> str:
    if step.outcome is Outcome.CONTAINED and step.via is not None:
        return f"contained in R{numbers[step.via]}"
    if step.outcome is Outcome.NOT_READ_BUDGET:
        return f"not read (budget): {step.size or 0:,} tokens"
    if step.outcome is Outcome.EXCLUDED:
        return f"excluded ({step.reason})"
    return "unavailable (reserved)"


def _coverage(report: AskReport) -> Line:
    return coverage_line(
        report.coverage,
        report.starting_points_read,
        len(report.observation.identity.asked.starting_points),
    )


def coverage_line(
    counted: Mapping[CoverageOutcome, int], starts_read: int, starts: int
) -> Line:
    """What an observation read, by outcome, as `ask` and `why` write it."""
    parts: list[Line] = [
        (Piece(f"{starts_read} of {_counted(starts, 'starting point')} read"),),
        (Piece(f"{_counted(counted[CoverageOutcome.READ], 'unit')} read in full"),),
    ]
    parts.extend(
        (Piece(f"{counted[outcome]:,} {said}"),)
        for outcome, said in _OTHER_OUTCOMES
        if counted[outcome]
    )
    return labelled("Coverage", *joined(parts))


def _pending(report: AskReport) -> Line:
    parts: list[Line] = [(Piece(str(len(report.pending))),)]
    for need, members in pending_groups(report.pending, report.observations):
        first = members[0].statement
        shown = WITHHELD if isinstance(first, Withheld) else f'"{started(first)}"'
        part = [
            Piece(need.kind.value, Style.KEYWORD),
            Piece(f" {len(members)}: {shown}"),
        ]
        if need.kind is NeedKind.SHOW:
            part.extend((Piece(" → "), Piece(need_object_written(need), Style.PLACE)))
        parts.append(tuple(part))
    return labelled("Pending", *joined(parts))


def _status(report: AskReport) -> Piece:
    observation = report.observation
    cause = cause_written(observation)
    if observation.cause is Cause.TRUNCATED:
        cause = f"{cause}: {_counted(report.claims, 'claim')} read before the cut"
    return Piece(f"{observation.status.value} ({cause})", Style.WARNING)


def _counted(count: int, name: str) -> str:
    """A number with its name, singular for one: `1 unit`, `3 units`."""
    return f"{count:,} {name}" if count == 1 else f"{count:,} {name}s"
