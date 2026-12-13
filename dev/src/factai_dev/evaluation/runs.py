"""The record of the runs: each case with its corpus, its observation and its status."""

import json
from collections.abc import Sequence
from dataclasses import dataclass

RUNS = "runs.json"
_FORMAT = 1


class RunsUnreadable(Exception):
    """The text is not a record of the runs of this version."""


@dataclass(frozen=True)
class Run:
    case: str
    set: str
    url: str
    revision: str
    observation: str
    status: str


def runs_text(runs: Sequence[Run]) -> str:
    """Return the record of the runs as it is written to its file."""
    written = {
        "format": _FORMAT,
        "runs": [
            {
                "case": run.case,
                "set": run.set,
                "corpus": {"url": run.url, "revision": run.revision},
                "observation": run.observation,
                "status": run.status,
            }
            for run in runs
        ],
    }
    return json.dumps(written, indent=2) + "\n"


def read_runs(text: str) -> tuple[Run, ...]:
    """Read the record of the runs back; raise RunsUnreadable."""
    try:
        read = json.loads(text)
        if read["format"] != _FORMAT:
            raise RunsUnreadable
        return tuple(
            Run(
                _text(one["case"]),
                _text(one["set"]),
                _text(one["corpus"]["url"]),
                _text(one["corpus"]["revision"]),
                _text(one["observation"]),
                _text(one["status"]),
            )
            for one in read["runs"]
        )
    except (ValueError, KeyError, TypeError):
        raise RunsUnreadable from None


def replaced(runs: Sequence[Run], new: Sequence[Run]) -> tuple[Run, ...]:
    """Return the runs with those of the cases run again replaced, in their place."""
    by_case = {run.case: run for run in new}
    kept = tuple(by_case.pop(run.case, run) for run in runs)
    return (*kept, *by_case.values())


def _text(value: object) -> str:
    if not isinstance(value, str):
        raise TypeError("not a text")
    return value
