"""The command line: `factai` and its commands."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .running import Program, run
    from .terminal import Streams

__all__ = ["Program", "Streams", "main", "run"]


def main(program: "Program | None" = None) -> None:
    """Run a program of factai, factai itself unless told, on the arguments of this process."""
    # Each process that analyses a document runs the program again, since spawn starts it
    # anew, and the program imports this function first: importing the commands here cost
    # 0.32 s in each. Status after one change in requests took 0.77-1.10 s, 0.52-0.62 s
    # without it.
    from . import running

    running.main(running.FACTAI if program is None else program)


def __getattr__(name: str) -> object:
    if name in ("Program", "run"):
        from . import running

        return getattr(running, name)
    if name == "Streams":
        from .terminal import Streams

        return Streams
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
