"""Errors of the configuration."""

import re
from collections.abc import Iterable
from enum import Enum

_SHOWN_NAME = re.compile(r"[A-Za-z0-9_-]{1,64}")


class Source(Enum):
    """Where the user wrote a key."""

    FILE = "file"
    ENVIRONMENT = "environment"
    COMMAND_LINE = "command_line"


class ConfigProblem(Enum):
    """Why the configuration cannot be used as the user wrote it."""

    UNREADABLE_FILE = "unreadable_file"
    DUPLICATE_KEY = "duplicate_key"
    UNKNOWN_KEY = "unknown_key"
    WRONG_VALUE = "wrong_value"
    MISSING_KEY = "missing_key"
    UNSUPPORTED_VERSION = "unsupported_version"
    NOT_FOR_PROVIDER = "not_for_provider"
    CLEARTEXT_ADDRESS = "cleartext_address"


class ConfigurationError(Exception):
    """The configuration cannot be used as the user wrote it.

    It names the key and where it was written, never the value: a value may be a
    provider key written where the name of its variable goes.
    """

    def __init__(
        self,
        problem: ConfigProblem,
        *,
        key: str | None = None,
        source: Source | None = None,
        host: str | None = None,
    ) -> None:
        super().__init__(problem, key, source, host)
        self.problem = problem
        # Dotted, as in the file; a variable that names no key is given by its own name.
        self.key = key
        self.source = source
        # The host a cleartext address would send text to, to list among the admitted ones.
        self.host = host


def shown_key(names: Iterable[object]) -> str | None:
    """Return the dotted key made of these names, if each is a word an error may carry."""
    words = [name for name in names if isinstance(name, str)]
    if not words or any(_SHOWN_NAME.fullmatch(word) is None for word in words):
        return None
    return ".".join(words)
