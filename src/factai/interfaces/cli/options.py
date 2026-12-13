"""The options every command of factai takes, written after the command."""

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Annotated

import typer


class OutputFormat(StrEnum):
    CONSOLE = "console"
    JSON = "json"


# Declared on each command, not on the program: the grammar puts them after the command.
Folder = Annotated[
    Path,
    typer.Option(
        "-C",
        metavar="FOLDER",
        show_default=False,
        help="Work on the repository this folder is in, not on the current one.",
    ),
]
Output = Annotated[
    OutputFormat,
    typer.Option("--format", help="Write the result for a person or as JSON."),
]
Verbosity = Annotated[
    int,
    typer.Option(
        "-v",
        count=True,
        show_default=False,
        help="Write the log on standard error: -v the steps, -vv their detail.",
    ),
]
LogFile = Annotated[
    Path | None,
    typer.Option(
        "--log",
        metavar="FILE",
        show_default=False,
        help="Add the log to this file too: a regular file of yours, or a new one.",
    ),
]

# What the value of each option must be, for the message when it is not.
ADMITTED = {
    "--format": "must be console or json",
    "--log": "must name a file",
    "-C": "must name a folder",
    "--lines": "must be a whole number from 1",
}


@dataclass(frozen=True)
class Common:
    folder: Path
    output: OutputFormat
    verbosity: int
    log: Path | None
