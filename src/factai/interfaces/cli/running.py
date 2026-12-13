"""Running `factai`: the command line parsed by factai's rules, and the code it ends with."""

import contextlib
import io
import sys
import warnings
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

import typer
import typer.rich_utils
from typer._click.exceptions import ClickException, UsageError

from ..surroundings import Surroundings
from .app import COMMANDS, app
from .options import ADMITTED
from .session import Session
from .terminal import Streams, Terminal
from .usage import usage_message

# The code of a command stopped by the user, as shells give it.
INTERRUPTED = 130


@dataclass(frozen=True)
class Program:
    """A program of factai: its name, its commands, and what runs them."""

    name: str
    app: typer.Typer
    commands: tuple[str, ...]


FACTAI = Program("factai", app, COMMANDS)


def run(
    arguments: Sequence[str],
    surroundings: Surroundings,
    streams: Streams,
    program: Program = FACTAI,
) -> int:
    """Run the command line and return its code: 0, 1, 2, or 130 when interrupted."""
    terminal = Terminal(streams, surroundings.environment)
    command = typer.main.get_command(program.app)
    with (
        _help_coloured(terminal.coloured_out()),
        warnings.catch_warnings(),
        # The help is written by the library, to what it takes as standard output.
        contextlib.redirect_stdout(streams.out),
        contextlib.redirect_stderr(streams.err),
    ):
        # A warning may repeat a line a library read from disk: a line of the corpus.
        warnings.simplefilter("ignore")
        try:
            # Not standalone: the library would end a usage error with code 2, which
            # for factai says that an observation is degraded.
            code = command.main(
                args=list(arguments),
                prog_name=program.name,
                standalone_mode=False,
                obj=Session(surroundings, terminal),
            )
        except UsageError as error:
            terminal.message(*usage_message(error, program.commands, ADMITTED))
            return 1
        except ClickException:
            terminal.message(
                "the command line cannot be taken.", f"See {program.name} --help."
            )
            return 1
    if code == INTERRUPTED:
        terminal.message("interrupted.")
    return code if isinstance(code, int) else 0


@contextlib.contextmanager
def _help_coloured(coloured: bool) -> Iterator[None]:
    """Colour the help by factai's rule: on a terminal only, whatever the library read.

    The library forces colours, into a pipe too, when GITHUB_ACTIONS, FORCE_COLOR or
    PY_COLORS was set as it was imported (typer 0.29.1).
    """
    read = typer.rich_utils.FORCE_TERMINAL
    typer.rich_utils.FORCE_TERMINAL = coloured
    try:
        yield
    finally:
        typer.rich_utils.FORCE_TERMINAL = read


def main(program: Program = FACTAI) -> None:
    for stream in (sys.stdout, sys.stderr):
        # A character the terminal cannot encode is written as its escape.
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(errors="backslashreplace")
    code = run(
        sys.argv[1:],
        Surroundings.of_this_process(),
        Streams(sys.stdout, sys.stderr, sys.stdin),
        program,
    )
    sys.exit(code)
