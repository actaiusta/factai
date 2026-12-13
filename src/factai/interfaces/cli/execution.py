"""The work of a command, with its log: what goes wrong is said, never shown as a trace."""

import contextlib
import logging
from collections.abc import Callable
from pathlib import Path

from factai.config import config_file

from .failures import expected_message, fault_of, log_file_message
from .log_file import LogFileRefused, open_log
from .logs import recording
from .options import Common
from .session import Session

_log = logging.getLogger(__name__)


def execute(session: Session, common: Common, work: Callable[[Path], int]) -> int:
    """Run the work on the folder named by -C and return the code the command ends with."""
    where = session.surroundings.working_folder
    terminal = session.terminal
    with contextlib.ExitStack() as opened:
        log_file = None
        if common.log is not None:
            try:
                log_file = opened.enter_context(
                    open_log(where / common.log, session.surroundings.user_id)
                )
            except LogFileRefused as refused:
                terminal.message(*log_file_message(refused))
                return 1
        opened.enter_context(
            recording(common.verbosity, terminal.streams.err, log_file)
        )
        folder = where / common.folder
        if not folder.is_dir():
            terminal.message(
                "the folder named by -C is not a folder.",
                "Name a folder of the repository, or leave -C out.",
            )
            return 1
        try:
            return work(folder)
        # The one place where any exception becomes a message: one factai foresees
        # says what to do; any other is a fault, named, with its place in the log.
        except Exception as error:  # noqa: BLE001
            surroundings = session.surroundings
            message = expected_message(
                error, config_file(surroundings.environment, surroundings.home)
            )
            if message is not None:
                terminal.message(*message)
                return 1
            fault = fault_of(error)
            terminal.message(
                f"internal error {fault.name}; please report it with the lines below."
            )
            _log.error("internal error %s\n%s", fault.name, fault.detail)
            return 1
