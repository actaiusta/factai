"""The command line of `factai-dev replay`: its options, its messages, its code."""

from pathlib import Path
from typing import Annotated

import typer

from factai.interfaces.cli.execution import execute
from factai.interfaces.cli.options import (
    Common,
    Folder,
    LogFile,
    Output,
    OutputFormat,
    Verbosity,
)
from factai.interfaces.cli.session import Session
from factai.store import ArchiveMissing

from .console import replay_lines
from .counts import replay_report
from .document import replay_document
from .replaying import NotForReplay, replay_observations

_HELP = "See factai-dev replay --help."


def replay(
    context: typer.Context,
    written: Annotated[
        list[str] | None,
        typer.Argument(
            metavar="O-…",
            show_default=False,
            help="Observations, by the start of their name.",
        ),
    ] = None,
    from_answers: Annotated[
        bool,
        typer.Option(
            "--from-answers",
            help="Work out the anchoring again from the recorded replies, without the model.",
        ),
    ] = False,
    every: Annotated[
        bool, typer.Option("--all", help="Replay every observation of the archive.")
    ] = False,
    folder: Folder = Path("."),
    output: Output = OutputFormat.CONSOLE,
    verbosity: Verbosity = 0,
    log: LogFile = None,
) -> int:
    """Replay observations from what they recorded, and say what comes out otherwise."""
    session: Session = context.obj
    named = written or []
    if not from_answers:
        session.terminal.message(
            "replay needs --from-answers: this version replays from the answers only.",
            _HELP,
        )
        return 1
    if bool(named) == every:
        session.terminal.message(
            "name the observations to replay, or write --all"
            + ("; not both." if every else "."),
            _HELP,
        )
        return 1

    def work(repository: Path) -> int:
        try:
            replays = replay_observations(
                session.surroundings, repository, named, every=every
            )
        except ArchiveMissing:
            session.terminal.message(
                "this repository has no archive, so no observation to replay.",
                "Ask a question in it first with factai ask.",
            )
            return 1
        except NotForReplay:
            session.terminal.message(
                "replay takes observations, such as O-3c1a.", _HELP
            )
            return 1
        report = replay_report(replays.replayed, replays.names)
        if output is OutputFormat.JSON:
            session.terminal.text(replay_document(report))
        else:
            session.terminal.lines(replay_lines(report))
        # A difference, or an observation not replayed, is a result: the code says so.
        return 0 if report.identical else 2

    return execute(session, Common(folder, output, verbosity, log), work)
