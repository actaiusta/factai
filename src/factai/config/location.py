"""Where the configuration file of the user is, computed without touching any file."""

import os
from collections.abc import Mapping
from pathlib import Path

_CONFIG_HOME_VARIABLE = "XDG_CONFIG_HOME"


def config_file(environment: Mapping[str, str], home: Path) -> Path:
    """Return the file of the user: under an absolute XDG_CONFIG_HOME, else under ~/.config."""
    configured = environment.get(_CONFIG_HOME_VARIABLE, "")
    # A relative value would resolve inside the folder the command starts from, which
    # may be the analysed repository: its author would then choose the model.
    folder = Path(configured) if os.path.isabs(configured) else home / ".config"
    return folder / "factai" / "config.yml"
