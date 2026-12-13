"""Errors of the archive."""

from enum import Enum
from pathlib import Path


class FolderRefusal(Enum):
    """Why a folder under the data folder cannot hold the archive."""

    SYMBOLIC_LINK = "symbolic_link"
    NOT_A_FOLDER = "not_a_folder"
    OTHER_OWNER = "other_owner"
    GROUP_OR_OTHERS_CAN_WRITE = "group_or_others_can_write"
    REPLACED = "replaced"


class ArchiveFolderRefused(Exception):
    """A folder on the way to the archive is not one that the user alone controls."""

    def __init__(self, folder: Path, refusal: FolderRefusal) -> None:
        super().__init__(folder, refusal)
        self.folder = folder
        self.refusal = refusal


class ArchiveMissing(Exception):
    """The repository has no archive, and none was to be made."""

    def __init__(self, folder: Path) -> None:
        super().__init__(folder)
        self.folder = folder


class TextDamage(Enum):
    """Why a text of the archive cannot be given back."""

    MISSING = "missing"
    UNREADABLE = "unreadable"
    ALTERED = "altered"


class StoredTextDamaged(Exception):
    """The archive does not hold, whole and unchanged, the text with this fingerprint."""

    def __init__(self, fingerprint: str, damage: TextDamage) -> None:
        super().__init__(fingerprint, damage)
        self.fingerprint = fingerprint
        self.damage = damage


class ArchiveProblem(Enum):
    """Why an archive is not one this version wrote and left whole."""

    NO_VERSION = "no_version"
    UNREADABLE_VERSION = "unreadable_version"
    UNREADABLE_DATABASE = "unreadable_database"
    NO_META = "no_meta"
    VERSIONS_DISAGREE = "versions_disagree"
    OTHER_IDENTIFIERS = "other_identifiers"
    OTHER_REPOSITORY = "other_repository"
    REMOVED_WHILE_OPENED = "removed_while_opened"


class ArchiveCorrupted(Exception):
    """The archive is damaged or is not the archive of this repository."""

    def __init__(self, folder: Path, problem: ArchiveProblem) -> None:
        super().__init__(folder, problem)
        self.folder = folder
        self.problem = problem


class ArchiveTooNew(Exception):
    """The archive was written by a later version of factai, with a later schema."""

    def __init__(self, folder: Path, schema: int, readable_since: str | None) -> None:
        super().__init__(folder, schema, readable_since)
        self.folder = folder
        self.schema = schema
        # The oldest version of factai that reads the archive, when the archive says it.
        self.readable_since = readable_since


class LockBusy(Exception):
    """Another process held the lock for longer than this one was to wait."""

    def __init__(self, name: str) -> None:
        super().__init__(name)
        self.name = name


class ArchiveInUse(Exception):
    """Another command of factai holds the archive: it is not removed under it."""

    def __init__(self, folder: Path) -> None:
        super().__init__(folder)
        self.folder = folder
