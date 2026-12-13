"""The archive of a repository, opened to read what it records."""

from pathlib import Path

from factai.corpus import Git, open_repository
from factai.interfaces import Surroundings
from factai.store import Archive, open_archive


def open_recorded(surroundings: Surroundings, folder: Path) -> Archive:
    """Open the archive of the repository in a folder; the state is not indexed.

    Raises ArchiveMissing, and makes no archive, when the repository has none.
    """
    repository = open_repository(folder, Git(surroundings.environment))
    return open_archive(
        repository.git_common_dir,
        environment=surroundings.environment,
        home=surroundings.home,
        user_id=surroundings.user_id,
        created_by=surroundings.version,
        create=False,
    )
