"""The archive: what factai keeps about a repository, outside the repository."""

from .archive import Archive, open_archive
from .database import Database
from .errors import (
    ArchiveCorrupted,
    ArchiveFolderRefused,
    ArchiveInUse,
    ArchiveMissing,
    ArchiveProblem,
    ArchiveTooNew,
    FolderRefusal,
    StoredTextDamaged,
    TextDamage,
)
from .left_behind import LeftArchive, archives_left_behind
from .removal import (
    ArchiveSummary,
    archive_to_remove,
    archives_gone,
    remove_archives,
)
from .tables.meta import ArchiveMeta
from .texts import StoredTexts, text_fingerprint

__all__ = [
    "Archive",
    "ArchiveCorrupted",
    "ArchiveFolderRefused",
    "ArchiveInUse",
    "ArchiveMeta",
    "ArchiveMissing",
    "ArchiveProblem",
    "ArchiveSummary",
    "ArchiveTooNew",
    "Database",
    "FolderRefusal",
    "LeftArchive",
    "StoredTextDamaged",
    "StoredTexts",
    "TextDamage",
    "archive_to_remove",
    "archives_gone",
    "archives_left_behind",
    "open_archive",
    "remove_archives",
    "text_fingerprint",
]
