"""The command line of `factai-dev eval report`: its options, its files, its messages, its code."""

from collections.abc import Callable
from pathlib import Path
from typing import Annotated, TypeVar

import typer

from factai.interfaces.cli.session import Session
from factai.view.console import Line, Piece, Style

from ..common import counted
from .corpus_measures import kept_stability
from .history import HistoryUnreadable
from .judgments import (
    JUDGMENTS,
    TO_JUDGE,
    DrawnOtherwise,
    Judged,
    JudgmentsRefused,
    judgments_text,
    numbered_findings,
    read_judgments,
    to_judge_text,
)
from .recorded import ObservationMissing, recorded_runs
from .report import Reported, report_text
from .runs import RUNS, RunsUnreadable, read_runs

_HELP = "See factai-dev eval report --help."
REPORT = "report.md"
_LABEL = 11
_T = TypeVar("_T")


class _Refused(Exception):
    """A usage error, with the lines of its message."""

    def __init__(self, *lines: str) -> None:
        super().__init__(*lines)
        self.lines = lines


def report_runs(
    context: typer.Context,
    work: Annotated[
        Path,
        typer.Option(
            "--workdir",
            metavar="FOLDER",
            show_default=False,
            help="The folder of the work of factai-dev eval run.",
        ),
    ],
    seed: Annotated[
        int,
        typer.Option(
            "--seed",
            show_default=False,
            help="The seed the items to judge are drawn with.",
        ),
    ],
) -> int:
    """Measure the recorded runs, and write what is to be judged."""
    session: Session = context.obj
    work = session.surroundings.working_folder / work
    try:
        lines = _report(session, work, seed)
    except _Refused as refused:
        session.terminal.message(*refused.lines)
        return 1
    session.terminal.lines(lines)
    return 0


def _report(session: Session, work: Path, seed: int) -> list[Line]:
    try:
        runs = read_runs((work / RUNS).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise _Refused(
            f"{work} has no {RUNS}: run factai-dev eval run in it first.", _HELP
        ) from None
    except (RunsUnreadable, UnicodeDecodeError):
        raise _Refused(
            f"{RUNS} in {work} is not a record of eval run.", _HELP
        ) from None
    try:
        recorded = recorded_runs(runs, work, session.surroundings)
    except ObservationMissing as missing:
        raise _Refused(
            f"the observation of case {missing.case} is not in the archive of its copy.",
            "An archive belongs to the place of its copy: report where eval run made it.",
        ) from None
    corpora = list(dict.fromkeys((run.url, run.revision) for run in runs))
    environment = session.surroundings.environment
    try:
        stability = kept_stability(
            work, corpora, session.surroundings.version, environment
        )
    except HistoryUnreadable:
        raise _Refused(
            "git could not read the history of a copy of a corpus.",
            "Run factai-dev eval run again with the same --workdir.",
        ) from None
    findings = numbered_findings(recorded.found)
    judged = _read(
        work / JUDGMENTS,
        judgments_text(findings, seed),
        lambda text: read_judgments(text, seed, findings),
    )
    (work / TO_JUDGE).write_text(to_judge_text(findings, seed), encoding="utf-8")
    reported = Reported(
        observed=recorded.observed,
        seed=seed,
        version=session.surroundings.version,
        stability=stability,
        findings=findings,
        judged=judged,
    )
    (work / REPORT).write_text(report_text(reported), encoding="utf-8")
    return _lines(len(recorded.observed), judged)


def _read(path: Path, skeleton: str, read: Callable[[str], _T]) -> _T:
    """Read a file to fill in, written first when it is not there: never written over."""
    if not path.exists():
        path.write_text(skeleton, encoding="utf-8")
    try:
        return read(path.read_text(encoding="utf-8"))
    except UnicodeDecodeError:
        raise _Refused(
            f"{path.name} is not a file of judgments: see its form.", _HELP
        ) from None
    except DrawnOtherwise as drawn:
        raise _Refused(
            f"{path.name} was drawn with seed {drawn.seed}.",
            f"Run it with --seed {drawn.seed}, or move the file away to draw anew.",
        ) from None
    except JudgmentsRefused as refused:
        raise _Refused(
            f"{path.name} is not a file of judgments: see {refused.field}.", _HELP
        ) from None


def _lines(observations: int, judged: Judged) -> list[Line]:
    given = sum(verdict is not None for verdict in judged.findings.values())
    return [
        _line("Report", f"{counted(observations, 'observation')} · {REPORT}"),
        _line(
            "To judge",
            f"{counted(len(judged.findings), 'finding')} · {given} judged"
            f" · {TO_JUDGE} · {JUDGMENTS}",
        ),
    ]


def _line(label: str, text: str) -> Line:
    return (Piece(f"{label:<{_LABEL}}", Style.LABEL), Piece(text))
