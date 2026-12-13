"""Every command starts here: the repository, its archive, and the state it is in."""

import contextlib
import logging
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from factai.corpus import Git, Repository, State, index, open_repository
from factai.store import Archive, LeftArchive, archives_left_behind, open_archive

from ..surroundings import Surroundings

_log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Opened:
    repository: Repository
    archive: Archive
    state: State
    # The archive was made by this command: the first one in the repository.
    first_run: bool
    # With a new archive, those a moved repository may have left; none otherwise.
    left_behind: tuple[LeftArchive, ...]


@contextlib.contextmanager
def opened(surroundings: Surroundings, folder: Path) -> Iterator[Opened]:
    """Open the repository a folder is in and its archive, and index the state."""
    git = Git(surroundings.environment)
    repository = open_repository(folder, git)
    _log.info("repository %s", repository.root)
    with open_archive(
        repository.git_common_dir,
        environment=surroundings.environment,
        home=surroundings.home,
        user_id=surroundings.user_id,
        created_by=surroundings.version,
    ) as archive:
        _log.info("archive %s", archive.folder)
        left_behind = (
            archives_left_behind(
                environment=surroundings.environment,
                home=surroundings.home,
                user_id=surroundings.user_id,
            )
            if archive.created
            else ()
        )
        began = time.monotonic()
        state = index(
            repository,
            archive,
            git,
            now=surroundings.now,
            processes=surroundings.processes,
        )
        _log.info(
            "indexed state %s: %d documents, %d files that are not, in %.2f s",
            state.id,
            len(state.documents),
            len(state.non_documents),
            time.monotonic() - began,
        )
        yield Opened(repository, archive, state, archive.created, left_behind)
