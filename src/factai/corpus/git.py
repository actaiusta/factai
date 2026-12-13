"""The one place that runs git, in the one way that runs nothing of the repository."""

import subprocess
from collections.abc import Mapping
from pathlib import Path

# A repository that is analysed may name programs in its own configuration: with
# these two options, the commands factai runs start neither a monitor nor a hook.
_OPTIONS = ("-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null")
_INHERITED_PREFIX = "GIT_"


class GitNotFound(Exception):
    """There is no git program to run."""


class GitFailed(Exception):
    """A git command ended with an error. It carries nothing git wrote."""

    def __init__(self, arguments: tuple[str, ...], status: int) -> None:
        super().__init__(arguments, status)
        self.arguments = arguments
        self.status = status


class Git:
    """Runs git commands with fixed options and an environment that changes none."""

    def __init__(self, environment: Mapping[str, str]) -> None:
        # A `GIT_*` variable can move the repository, its index or its configuration.
        self._environment = {
            name: value
            for name, value in environment.items()
            if not name.startswith(_INHERITED_PREFIX)
        }
        # Never asks for a password: a command would wait for one forever.
        self._environment["GIT_TERMINAL_PROMPT"] = "0"

    def run(self, folder: Path, *arguments: str) -> bytes:
        """Run one command in a folder and return what it wrote; raise GitFailed."""
        try:
            done = subprocess.run(  # noqa: S603 - a list of fixed arguments, no shell
                ("git", *_OPTIONS, *arguments),  # noqa: S607 - the git of the user
                cwd=folder,
                env=self._environment,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                check=False,
            )
        except FileNotFoundError:
            raise GitNotFound from None
        if done.returncode != 0:
            raise GitFailed(arguments, done.returncode)
        return done.stdout
