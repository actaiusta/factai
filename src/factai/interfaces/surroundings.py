"""What a command takes from the process it runs in; everything else it computes."""

import os
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from importlib import metadata
from pathlib import Path

from factai.config import ModelSettings
from factai.providers import Provider, provider_for

# The provider of the model the settings name; the only effect that leaves the machine.
ProviderOf = Callable[[ModelSettings, Mapping[str, str]], Provider]


@dataclass(frozen=True)
class Surroundings:
    environment: Mapping[str, str]
    home: Path
    user_id: int
    # Where the command runs: a folder named by the user is taken from here.
    working_folder: Path
    now: Callable[[], datetime]
    # The running version of factai, recorded in a new archive.
    version: str
    # How many documents are analysed at once; by default one for each processor.
    processes: int | None = None
    # Seconds that only go forward: how long a request to the model takes.
    clock: Callable[[], float] = time.monotonic
    providers: ProviderOf = provider_for

    @classmethod
    def of_this_process(cls) -> "Surroundings":
        return cls(
            environment=dict(os.environ),
            home=Path.home(),
            user_id=os.getuid(),
            working_folder=Path.cwd(),
            now=lambda: datetime.now(UTC),
            version=metadata.version("factai"),
        )
