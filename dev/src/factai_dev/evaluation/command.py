"""The command line of `factai-dev eval run`: its options, its lines, its messages, its code."""

from pathlib import Path
from typing import Annotated

import typer

from factai.interfaces.cli.session import Session
from factai.view.console import Line, Piece, Style

from ..common import counted
from .cases import CaseRefused, read_cases
from .corpora import CopyFailed, CopyOfAnother, copy_at
from .running import run_case
from .runs import RUNS, Run, RunsUnreadable, read_runs, replaced, runs_text

_HELP = "See factai-dev eval run --help."


def run_cases(
    context: typer.Context,
    cases: Annotated[
        Path,
        typer.Argument(
            metavar="CASES",
            show_default=False,
            help="A file of a case, or a folder of them.",
        ),
    ],
    work: Annotated[
        Path,
        typer.Option(
            "--workdir",
            metavar="FOLDER",
            show_default=False,
            help="Where the copies of the corpora, their archives and the runs are kept.",
        ),
    ],
) -> int:
    """Run the cases of the evaluation with the model of the configuration."""
    session: Session = context.obj
    # Factai takes -C from the working folder: a relative copy would be found twice over.
    here = session.surroundings.working_folder
    cases, work = here / cases, here / work
    try:
        read = read_cases(cases)
    except CaseRefused as refused:
        session.terminal.message(
            f"{refused.path.name} is not a case of this version: see {refused.field}.",
            _HELP,
        )
        return 1
    work.mkdir(parents=True, exist_ok=True)
    try:
        earlier = (
            read_runs((work / RUNS).read_text(encoding="utf-8"))
            if (work / RUNS).exists()
            else ()
        )
    except (RunsUnreadable, UnicodeDecodeError):
        session.terminal.message(
            f"{RUNS} in {work} is not a record of eval run.",
            "Move it, or choose another --workdir.",
        )
        return 1
    data = work / "data"
    runs: list[Run] = []
    for case in read:
        try:
            copy = copy_at(
                case.url, case.revision, work, session.surroundings.environment
            )
        except CopyFailed:
            session.terminal.message(
                f"the copy of {case.url} at {case.revision[:12]} could not be made.",
                "Check the address and the network, then run it again.",
            )
            return 1
        except CopyOfAnother as another:
            session.terminal.message(
                f"the folder {another.folder} holds a copy of another corpus.",
                "Move it, or choose another --workdir.",
            )
            return 1
        ran = run_case(case, copy, data, session.surroundings)
        if ran.observation is None:
            session.terminal.message(
                f"case {case.id}: factai ask ended with code {ran.code}.", *ran.message
            )
            return 1
        runs.append(
            Run(
                case.id,
                case.set,
                case.url,
                case.revision,
                ran.observation,
                ran.status or "",
            )
        )
        # Rewritten after each case: a run stopped halfway keeps what it did, and the
        # cases not run this time keep their runs.
        (work / RUNS).write_text(runs_text(replaced(earlier, runs)))
    complete = sum(1 for one in runs if one.status == "complete")
    session.terminal.lines(_lines(runs, complete))
    return 0 if complete == len(runs) else 2


def _lines(runs: list[Run], complete: int) -> list[Line]:
    """One line for each case, its observation and its status; then the count."""
    width = max(len(run.case) for run in runs)
    lines: list[Line] = [
        (
            Piece(f"{run.case:<{width}}  ", Style.LABEL),
            Piece(f"{run.observation}  {run.status}"),
        )
        for run in runs
    ]
    lines.append((Piece(f"{counted(len(runs), 'case')} · {complete} complete"),))
    return lines
