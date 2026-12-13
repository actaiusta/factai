"""Where the archive of a repository is kept, computed without touching any file."""

import hashlib
import os
from collections.abc import Mapping
from pathlib import Path

_DATA_HOME_VARIABLE = "XDG_DATA_HOME"
_ARCHIVE_ID_LENGTH = 16


def data_folder(environment: Mapping[str, str], home: Path) -> Path:
    """Return the data folder of the user: an absolute XDG_DATA_HOME, else ~/.local/share."""
    configured = environment.get(_DATA_HOME_VARIABLE, "")
    # A relative value would resolve inside the folder the command starts from, which
    # may be the analysed repository: it is ignored, as the XDG specification prescribes.
    if os.path.isabs(configured):
        return Path(configured)
    return home / ".local" / "share"


def archive_id(git_common_dir: Path) -> str:
    """Return the name of the archive folder for a repository, from its git common directory.

    The path must be the resolved one: every worktree of a repository then shares the id.
    """
    if not git_common_dir.is_absolute():
        raise ValueError("the git common directory must be an absolute path")
    # The bytes as the operating system gives them: a path that is not valid UTF-8
    # has an id too, and the id does not depend on the locale.
    digest = hashlib.sha256(os.fsencode(git_common_dir)).hexdigest()
    return digest[:_ARCHIVE_ID_LENGTH]
