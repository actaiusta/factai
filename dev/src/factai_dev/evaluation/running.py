"""A case run as a person would run it: `factai ask` in the copy of its corpus."""

import dataclasses
import io
import json
from dataclasses import dataclass
from pathlib import Path

from factai.interfaces import Surroundings
from factai.interfaces.cli import Streams, run

from .cases import Case


@dataclass(frozen=True)
class Ran:
    """What became of a case: its code, its observation and its status, or factai's message."""

    code: int
    observation: str | None
    status: str | None
    message: tuple[str, ...]


def run_case(case: Case, copy: Path, data: Path, surroundings: Surroundings) -> Ran:
    """Ask the question of a case in its copy, with the archive in the folder of the work."""
    starting = (option for key in case.starting_points for option in ("--from", key))
    arguments = ["ask", case.question, *starting, "--format", "json", "-C", str(copy)]
    out, err = io.StringIO(), io.StringIO()
    asking = dataclasses.replace(
        surroundings,
        environment={**surroundings.environment, "XDG_DATA_HOME": str(data)},
        working_folder=copy,
    )
    code = run(arguments, asking, Streams(out, err, io.StringIO()))
    if code not in (0, 2):
        return Ran(code, None, None, tuple(err.getvalue().splitlines()))
    envelope = json.loads(out.getvalue())
    return Ran(
        code,
        str(envelope["observation"]["id"]),
        str(envelope["status"]["code"]),
        (),
    )
