"""The program `factai` and its commands."""

from collections.abc import Mapping
from pathlib import Path
from typing import Annotated

import typer

from factai import knowledge
from factai.reading import Status
from factai.view.console import (
    NO_ARCHIVE,
    NONE_GONE,
    NOTHING_REMOVED,
    OBSERVATION_QUESTION,
    Piece,
    anchor_lines_of,
    archive_lines,
    archive_question,
    ask_lines,
    findings_lines,
    first_run_line,
    gone_lines,
    left_behind_lines,
    map_lines,
    observation_lines,
    plan_lines,
    removed_count_line,
    removed_folder_line,
    removed_observation_line,
    status_lines,
    unit_lines,
    why_lines,
)
from factai.view.envelope import (
    ask_envelope,
    findings_envelope,
    json_text,
    map_envelope,
    plan_envelope,
    rm_envelope,
    rm_observation_envelope,
    show_envelope,
    status_envelope,
    why_envelope,
)
from factai.view.names import shortest_names
from factai.view.report import AnchorReport, FindingsForm, FindingsView, PlanReport

from ..operations import (
    NotAnObservation,
    ObservationToRemove,
    Opened,
    archive_of,
    ask,
    findings,
    gone,
    model_for,
    observation_named,
    observation_to_remove,
    opened,
    remove,
    remove_observation,
    show,
    state_map,
    status,
    why,
)
from .execution import execute
from .failures import interrupted_message
from .options import Common, Folder, LogFile, Output, OutputFormat, Verbosity
from .session import Session

app = typer.Typer(
    name="factai",
    add_completion=False,
    # The help is written by factai: markup there is factai's own.
    rich_markup_mode="rich",
    # A trace drawn by the library could show the variables of a frame: corpus text.
    pretty_exceptions_enable=False,
)


def _version(context: typer.Context, asked: bool) -> None:
    """Write the version and end, before any command is parsed or run."""
    if not asked:
        return
    session: Session = context.obj
    session.terminal.text(f"factai {session.surroundings.version}\n")
    raise typer.Exit(0)


@app.callback()
def _program(
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            is_eager=True,
            callback=_version,
            help="Write the version of factai and end.",
        ),
    ] = False,
) -> None:
    """Privacy-oriented Knowledge Versioning System"""


@app.command("status")
def _status(
    context: typer.Context,
    every_decayed: Annotated[
        bool,
        typer.Option(
            "--findings", help="List every decayed finding, not the first five."
        ),
    ] = False,
    folder: Folder = Path("."),
    output: Output = OutputFormat.CONSOLE,
    verbosity: Verbosity = 0,
    log: LogFile = None,
) -> int:
    """Show the state of the repository, its documents, and what is known in it."""
    session: Session = context.obj
    common = Common(folder, output, verbosity, log)

    def work(repository: Path) -> int:
        with opened(session.surroundings, repository) as now:
            _new_archive_notes(session, now)
            report = status(now)
        home = session.surroundings.home
        if output is OutputFormat.JSON:
            session.terminal.text(json_text(status_envelope(report)))
        else:
            session.terminal.lines(
                status_lines(report, home=home, every_decayed=every_decayed)
            )
        return 0

    return execute(session, common, work)


@app.command("show")
def _show(
    context: typer.Context,
    written: Annotated[
        str,
        typer.Argument(
            metavar="UNIT",
            show_default=False,
            help="A unit, by the end of its key.",
        ),
    ],
    most_lines: Annotated[
        int | None,
        typer.Option(
            "--lines", min=1, metavar="N", help="Show at most N lines of the text."
        ),
    ] = None,
    folder: Folder = Path("."),
    output: Output = OutputFormat.CONSOLE,
    verbosity: Verbosity = 0,
    log: LogFile = None,
) -> int:
    """Show a unit of the state with its text."""
    session: Session = context.obj

    def work(repository: Path) -> int:
        with opened(session.surroundings, repository) as now:
            _new_archive_notes(session, now)
            report = show(now, written, most_lines)
        if output is OutputFormat.JSON:
            session.terminal.text(json_text(show_envelope(now.state, report)))
        else:
            session.terminal.lines(unit_lines(report))
        return 0

    return execute(session, Common(folder, output, verbosity, log), work)


@app.command("map")
def _map(
    context: typer.Context,
    written: Annotated[
        str | None,
        typer.Argument(
            metavar="WHERE",
            show_default=False,
            help="A folder or a unit, by the end of its key; the root without one.",
        ),
    ] = None,
    depth: Annotated[
        int,
        typer.Option("--depth", min=1, metavar="N", help="Open N levels below it."),
    ] = 1,
    every_value: Annotated[
        bool,
        typer.Option("--all", help="List the values too, not only their count."),
    ] = False,
    folder: Folder = Path("."),
    output: Output = OutputFormat.CONSOLE,
    verbosity: Verbosity = 0,
    log: LogFile = None,
) -> int:
    """List the folders, documents and units of the state as a tree."""
    session: Session = context.obj

    def work(repository: Path) -> int:
        with opened(session.surroundings, repository) as now:
            _new_archive_notes(session, now)
            report = state_map(now, written, depth, every_value)
        if output is OutputFormat.JSON:
            session.terminal.text(json_text(map_envelope(now.state, report)))
        else:
            session.terminal.lines(map_lines(report))
        return 0

    return execute(session, Common(folder, output, verbosity, log), work)


@app.command("findings")
def _findings(
    context: typer.Context,
    observation: Annotated[
        str | None,
        typer.Argument(
            metavar="OBSERVATION",
            show_default=False,
            help="An observation, such as O-3c1a: its findings, each whole.",
        ),
    ] = None,
    last: Annotated[
        bool,
        typer.Option("--last", help="The findings of the newest observation."),
    ] = False,
    decayed: Annotated[
        bool,
        typer.Option("--decayed", help="The findings that no longer hold, with why."),
    ] = False,
    pending: Annotated[
        bool, typer.Option("--pending", help="The claims waiting, by what they need.")
    ] = False,
    every: Annotated[
        bool,
        typer.Option(
            "--all",
            help=(
                "Every observation with its findings; with --pending, also the claims"
                " of decayed observations and unreadable elements."
            ),
        ),
    ] = False,
    folder: Folder = Path("."),
    output: Output = OutputFormat.CONSOLE,
    verbosity: Verbosity = 0,
    log: LogFile = None,
) -> int:
    """Show what is known in the state: the observations, the findings of one or of all, the claims waiting."""
    session: Session = context.obj
    refused = _refused_findings(observation is not None, last, decayed, pending, every)
    if refused is not None:
        session.terminal.message(refused)
        return 1
    view = (
        FindingsView.DECAYED
        if decayed
        else FindingsView.PENDING
        if pending
        else FindingsView.VALID
    )
    form = (
        FindingsForm.ONE
        if observation is not None or last
        else FindingsForm.ALL
        if every and not pending
        else FindingsForm.INDEX
    )

    def work(repository: Path) -> int:
        with opened(session.surroundings, repository) as now:
            _new_archive_notes(session, now)
            report = findings(now, view, every, form, observation)
        if output is OutputFormat.JSON:
            session.terminal.text(json_text(findings_envelope(now.state, report)))
        else:
            session.terminal.lines(findings_lines(report))
        return 0

    return execute(session, Common(folder, output, verbosity, log), work)


def _refused_findings(
    named: bool, last: bool, decayed: bool, pending: bool, every: bool
) -> str | None:
    """Why the options of findings do not go together, or None when they do."""
    if decayed and pending:
        return "--decayed and --pending show different lists; use one."
    if (decayed or pending) and (named or last):
        return "--decayed and --pending take no observation."
    if every and decayed:
        return "--all goes with --pending, or alone."
    if named + last + (every and not pending) > 1:
        return "an observation, --last and --all are different forms; use one."
    return None


@app.command("ask")
def _ask(
    context: typer.Context,
    question: Annotated[
        str,
        typer.Argument(
            metavar="QUESTION",
            show_default=False,
            help="The question, in quotes.",
        ),
    ],
    starting_points: Annotated[
        list[str],
        typer.Option(
            "--from",
            metavar="UNIT",
            show_default=False,
            help="A unit the reading starts from, by the end of its key; repeat it for more.",
        ),
    ],
    planning: Annotated[
        bool,
        typer.Option(
            "--plan", help="Show what would be read, and how large it is; send nothing."
        ),
    ] = False,
    fresh: Annotated[
        bool,
        typer.Option(
            "--fresh", help="Ask the model even if the same question was answered."
        ),
    ] = False,
    model_option: Annotated[
        str | None,
        typer.Option(
            "--model",
            metavar="PROVIDER:NAME",
            show_default=False,
            help="The model to ask, in place of the one configured.",
        ),
    ] = None,
    folder: Folder = Path("."),
    output: Output = OutputFormat.CONSOLE,
    verbosity: Verbosity = 0,
    log: LogFile = None,
) -> int:
    """Ask a question of the model on the units it starts from: facts anchored to the text."""
    session: Session = context.obj

    def work(repository: Path) -> int:
        # Before the state is indexed: a missing key ends the command first.
        model = model_for(session.surroundings, model_option, planning=planning)
        with opened(session.surroundings, repository) as now:
            _new_archive_notes(session, now)
            answered = ask(
                now,
                model,
                question,
                starting_points,
                fresh=fresh,
                surroundings=session.surroundings,
            )
        if isinstance(answered, PlanReport):
            if output is OutputFormat.JSON:
                session.terminal.text(json_text(plan_envelope(now.state, answered)))
            else:
                session.terminal.lines(plan_lines(answered))
            return 0
        report = answered.report
        if output is OutputFormat.JSON:
            session.terminal.text(json_text(ask_envelope(now.state, report)))
        else:
            session.terminal.lines(ask_lines(report))
        if answered.failure is not None:
            session.terminal.message(
                *interrupted_message(answered.failure, model.settings)
            )
        return 0 if report.observation.status is Status.COMPLETE else 2

    return execute(session, Common(folder, output, verbosity, log), work)


@app.command("why")
def _why(
    context: typer.Context,
    written: Annotated[
        str,
        typer.Argument(
            metavar="F-…|F-…#N|A-…|O-…",
            show_default=False,
            help=(
                "A finding, an anchor of a finding, a claim or an observation,"
                " by the start of its name."
            ),
        ),
    ],
    texts: Annotated[
        bool,
        typer.Option(
            "--text", help="Also write every text read and the reply, as kept."
        ),
    ] = False,
    folder: Folder = Path("."),
    output: Output = OutputFormat.CONSOLE,
    verbosity: Verbosity = 0,
    log: LogFile = None,
) -> int:
    """Show what a finding stands on, one of its anchors, where a claim comes from, what an
    observation did."""
    session: Session = context.obj

    def work(repository: Path) -> int:
        with opened(session.surroundings, repository) as now:
            _new_archive_notes(session, now)
            report = why(now, written, texts=texts)
        if output is OutputFormat.JSON:
            session.terminal.text(json_text(why_envelope(now.state, report)))
        elif isinstance(report, AnchorReport):
            session.terminal.lines(anchor_lines_of(report))
        else:
            session.terminal.lines(why_lines(report))
        return 0

    return execute(session, Common(folder, output, verbosity, log), work)


@app.command("rm")
def _rm(
    context: typer.Context,
    written: Annotated[
        str | None,
        typer.Argument(
            metavar="O-…",
            show_default=False,
            help="An observation to remove, by the start of its name.",
        ),
    ] = None,
    every_gone: Annotated[
        bool,
        typer.Option(
            "--gone",
            help=(
                "Remove the archives whose repository is no longer at its recorded"
                " path, from any folder."
            ),
        ),
    ] = False,
    confirmed: Annotated[
        bool, typer.Option("--yes", help="Remove without asking first.")
    ] = False,
    folder: Folder = Path("."),
    output: Output = OutputFormat.CONSOLE,
    verbosity: Verbosity = 0,
    log: LogFile = None,
) -> int:
    """Remove for good what factai keeps: the archive of the repository, with --gone
    those of repositories no longer at their path, or one observation."""
    session: Session = context.obj
    terminal = session.terminal
    json = output is OutputFormat.JSON
    if written is not None and every_gone:
        terminal.message("--gone and an observation are different forms; use one.")
        return 1
    named = None
    if written is not None:
        try:
            named = observation_named(written)
        except NotAnObservation as refused:
            terminal.message(*_not_an_observation(refused, written))
            return 1
    # Refused before anything is read: without a person to answer, nothing is removed.
    if not confirmed and (json or not terminal.can_ask()):
        terminal.message(
            "rm removes for good, and asks first.",
            "Add --yes to remove without asking.",
        )
        return 1
    home = session.surroundings.home

    def work(repository: Path) -> int:
        if named is not None:
            return _rm_observation(session, repository, named, confirmed, json)
        if every_gone:
            archives = gone(session.surroundings)
            if not archives and not json:
                terminal.lines([(Piece(NONE_GONE),)])
                return 0
            shown = gone_lines(archives, home)
        else:
            found = archive_of(session.surroundings, repository)
            archives = () if found is None else (found,)
            if not archives and not json:
                terminal.lines([(Piece(NO_ARCHIVE),)])
                return 0
            shown = [] if found is None else archive_lines(found, home)
        if json:
            remove(session.surroundings, archives)
            terminal.text(json_text(rm_envelope(archives)))
            return 0
        terminal.lines(shown)
        if not confirmed and not _yes(terminal.ask(archive_question(len(archives)))):
            terminal.lines([(Piece(NOTHING_REMOVED),)])
            return 0
        remove(session.surroundings, archives)
        terminal.lines(
            [
                removed_count_line(len(archives))
                if every_gone
                else removed_folder_line(archives[0].folder, home)
            ]
        )
        return 0

    return execute(session, Common(folder, output, verbosity, log), work)


def _rm_observation(
    session: Session,
    repository: Path,
    named: knowledge.Named,
    confirmed: bool,
    json: bool,
) -> int:
    surroundings, terminal = session.surroundings, session.terminal
    if not confirmed:
        planned = observation_to_remove(surroundings, repository, named)
        if planned is None:
            terminal.lines([(Piece(NO_ARCHIVE),)])
            return 0
        names = _removal_names(planned)
        terminal.lines(observation_lines(planned.removal, names))
        if not _yes(terminal.ask(OBSERVATION_QUESTION)):
            terminal.lines([(Piece(NOTHING_REMOVED),)])
            return 0
        # Named whole: what was shown is what is removed, whatever was added since.
        whole = knowledge.named(planned.removal.observation.id)
        if remove_observation(surroundings, repository, whole) is None:
            terminal.lines([(Piece(NO_ARCHIVE),)])
            return 0
        terminal.lines(
            [removed_observation_line(names[planned.removal.observation.id])]
        )
        return 0
    done = remove_observation(surroundings, repository, named)
    if json:
        removal = None if done is None else done.removal
        terminal.text(json_text(rm_observation_envelope(removal)))
        return 0
    if done is None:
        terminal.lines([(Piece(NO_ARCHIVE),)])
        return 0
    names = _removal_names(done)
    terminal.lines(
        [
            *observation_lines(done.removal, names),
            removed_observation_line(names[done.removal.observation.id]),
        ]
    )
    return 0


def _removal_names(found: ObservationToRemove) -> Mapping[str, str]:
    """Names by their shortest start among those of the archive before the removal."""
    return shortest_names((*found.observations, *found.findings))


def _not_an_observation(refused: NotAnObservation, written: str) -> tuple[str, str]:
    if refused.kind is knowledge.Kind.FINDING:
        return (
            (
                "a finding stays while an observation supports it;"
                " remove an observation instead."
            ),
            f"factai why {written} lists the observations that support it.",
        )
    if refused.kind is knowledge.Kind.CLAIM:
        return (
            (
                "a claim is part of the reply of its observation;"
                " remove the observation instead."
            ),
            f"factai why {written} names it.",
        )
    return (
        "rm takes the name of an observation, O-….",
        "List the observations with factai findings.",
    )


def _yes(answer: str) -> bool:
    return answer.strip().lower() in {"y", "yes"}


def _new_archive_notes(session: Session, now: Opened) -> None:
    """Say that the archive is new, before the command answers: also if it then fails."""
    if not now.first_run:
        return
    home = session.surroundings.home
    session.terminal.note(
        [
            *left_behind_lines(now.left_behind, home),
            first_run_line(now.state, now.archive.folder, home),
        ]
    )


COMMANDS = tuple(
    command.name or "" for command in app.registered_commands if command.name
)
