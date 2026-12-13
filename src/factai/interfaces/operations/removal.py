"""Removing what factai keeps: an archive, those of repositories gone, an observation."""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from factai import knowledge
from factai.corpus import Git, open_repository
from factai.store import (
    Archive,
    ArchiveMissing,
    ArchiveSummary,
    archive_to_remove,
    archives_gone,
    open_archive,
    remove_archives,
)
from factai.store import removal as archive_removal
from factai.store.tables import findings as finding_tables

from ..surroundings import Surroundings
from .naming import NamesAmbiguous, NoSuchName


def archive_of(surroundings: Surroundings, folder: Path) -> ArchiveSummary | None:
    """Describe the archive of the repository a folder is in; None when it has none."""
    repository = open_repository(folder, Git(surroundings.environment))
    return archive_to_remove(
        repository.git_common_dir,
        environment=surroundings.environment,
        home=surroundings.home,
        user_id=surroundings.user_id,
    )


def gone(surroundings: Surroundings) -> tuple[ArchiveSummary, ...]:
    """Describe the archives whose repository is no longer at its recorded path."""
    return archives_gone(
        environment=surroundings.environment,
        home=surroundings.home,
        user_id=surroundings.user_id,
    )


def remove(surroundings: Surroundings, archives: Sequence[ArchiveSummary]) -> None:
    remove_archives(
        archives,
        environment=surroundings.environment,
        home=surroundings.home,
        user_id=surroundings.user_id,
    )


class NotAnObservation(Exception):
    """What was written to remove is not the name of an observation."""

    def __init__(self, kind: knowledge.Kind | None) -> None:
        super().__init__(kind)
        # A finding or a claim, which are named otherwise; None for anything else.
        self.kind = kind


@dataclass(frozen=True)
class ObservationToRemove:
    removal: knowledge.ObservationRemoval
    # Every name of the archive before the removal: they are abbreviated among them.
    observations: tuple[str, ...]
    findings: tuple[str, ...]


def observation_named(written: str) -> knowledge.Named:
    """Read the name of an observation; raise NotAnObservation."""
    try:
        named = knowledge.named(written)
    except knowledge.NotAName:
        raise NotAnObservation(None) from None
    if named.kind is not knowledge.Kind.OBSERVATION:
        raise NotAnObservation(named.kind)
    return named


def observation_to_remove(
    surroundings: Surroundings, folder: Path, named: knowledge.Named
) -> ObservationToRemove | None:
    """Say what removing the observation would do; None when the repository has no archive.

    Raises NoSuchName or NamesAmbiguous.
    """
    try:
        with _archive(surroundings, folder, alone=False) as archive:
            return _to_remove(archive, named)
    except ArchiveMissing:
        return None


def remove_observation(
    surroundings: Surroundings, folder: Path, named: knowledge.Named
) -> ObservationToRemove | None:
    """Remove the observation, with no other command in the archive; None without one.

    Raises NoSuchName, NamesAmbiguous or ArchiveInUse.
    """
    try:
        with _archive(surroundings, folder, alone=True) as archive:
            found = _to_remove(archive, named)
            knowledge.remove_observation(archive, found.removal)
            return found
    except ArchiveMissing:
        return None


def _archive(surroundings: Surroundings, folder: Path, *, alone: bool) -> Archive:
    repository = open_repository(folder, Git(surroundings.environment))
    return open_archive(
        repository.git_common_dir,
        environment=surroundings.environment,
        home=surroundings.home,
        user_id=surroundings.user_id,
        created_by=surroundings.version,
        create=False,
        # Read when the archive is opened: what the other commands are waited for.
        alone_for=archive_removal.IN_USE_WAIT_SECONDS if alone else None,
    )


def _to_remove(archive: Archive, named: knowledge.Named) -> ObservationToRemove:
    found = knowledge.resolve(archive, named)
    if isinstance(found, knowledge.Unknown):
        raise NoSuchName
    if isinstance(found, knowledge.Ambiguous):
        raise NamesAmbiguous(found.candidates, found.more)
    removal = knowledge.removal_of(archive, found.name)
    if removal is None:
        raise NoSuchName
    with archive.database.reading() as connection:
        finding_names = finding_tables.read_finding_names(connection)
    return ObservationToRemove(
        removal, knowledge.observation_names(archive), finding_names
    )
