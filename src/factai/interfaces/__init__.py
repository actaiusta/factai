"""The ways factai is used: in this version, the command line."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .surroundings import Surroundings

__all__ = ["Surroundings"]


def __getattr__(name: str) -> object:
    # The program imports this package first, as does each process that analyses a
    # document, since spawn runs the program again in it: what is used loads when asked.
    if name == "Surroundings":
        from .surroundings import Surroundings

        return Surroundings
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
