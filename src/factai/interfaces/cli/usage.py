"""A command line factai does not take: what is wrong, named only by what factai defines.

The messages of the parser repeat what was written, and a question left without
quotes would end up in them.
"""

from collections.abc import Iterable, Mapping

from typer._click.core import Context
from typer._click.exceptions import (
    BadOptionUsage,
    BadParameter,
    MissingParameter,
    NoSuchOption,
    UsageError,
)

from .failures import Message


def usage_message(
    error: UsageError, commands: Iterable[str], admitted: Mapping[str, str]
) -> Message:
    """Return the message of a command line not taken.

    ``admitted`` says, by the name of an option, what its value must be.
    """
    path = _command_path(error.ctx)
    help_line = f"See {path} --help."
    if isinstance(error, MissingParameter):
        return (f"{_option_of(error)} is required.", help_line)
    if isinstance(error, BadParameter):
        option = _option_of(error)
        return (
            f"{option} {admitted.get(option, 'has a value factai does not take')}.",
            help_line,
        )
    if isinstance(error, NoSuchOption):
        return (f"{path} has no such option.", help_line)
    if isinstance(error, BadOptionUsage):
        return (f"{error.option_name} needs a value.", help_line)
    if error.ctx is None or error.ctx.parent is None:
        return (f"the commands are {', '.join(commands)}.", help_line)
    return (
        f"too many arguments for {path}; write a text with spaces between quotes.",
        help_line,
    )


def _command_path(context: Context | None) -> str:
    return context.command_path if context is not None else "factai"


def _option_of(error: BadParameter) -> str:
    """The name factai gave the option: the longest, which says the most."""
    names = getattr(error.param, "opts", None) or ["the value"]
    return str(max(names, key=len))
