"""What a state of a repository is made of."""

from dataclasses import dataclass
from enum import Enum

from factai.packs import CandidateKind, Kind

from .obscuring import kind_named


class PathStatus(Enum):
    """How a path of the working folder differs from the commit."""

    MODIFIED = "modified"
    ADDED = "added"
    DELETED = "deleted"


class NotDocument(Enum):
    """Why a file of the state is not a document."""

    NOT_REGULAR = "not_regular"
    BINARY = "binary"
    UNSUPPORTED_PATH = "unsupported_path"


class Exclusion(Enum):
    """Why a document is neither analysed nor read."""

    TOO_LARGE = "too_large"
    FACTAI_RULES = "factai_rules"
    NOT_FOR_READING = "not_for_reading"
    LOCKFILE = "lockfile"


class FormatReason(Enum):
    """Why a document is read as plain text instead of in the format of its name."""

    PARSE_ERROR = "parse_error"
    ERROR = "error"
    DUPLICATE_KEY = "duplicate_key"


@dataclass(frozen=True)
class Document:
    """A text file of the state."""

    path: str
    # Stays in the archive: taken on the bytes, it would tell a secret by trial.
    bytes_fingerprint: str
    status: PathStatus | None
    exclusion: Exclusion | None
    # The format its units come from: `text` when it has only the root.
    format: str
    format_reason: FormatReason | None
    # False when excluded, and when its reserved text could not be found: then
    # nothing of it is shown, searched or recorded.
    readable: bool
    # The four are None for a document that is excluded.
    obscured_fingerprint: str | None
    producer: str | None
    rules_fingerprint: str | None


@dataclass(frozen=True)
class NonDocument:
    """A file of the state that is not a document; its path need not be valid UTF-8."""

    path: bytes
    reason: NotDocument
    status: PathStatus | None


@dataclass(frozen=True)
class State:
    """The content of a repository at one moment: a commit and the changes not committed."""

    id: str
    revision: str
    # The fingerprint of the changes not committed; None when there are none.
    uncommitted: str | None
    object_format: str
    # In the order of their paths.
    documents: tuple[Document, ...]
    non_documents: tuple[NonDocument, ...]
    # Files of the commit that are no longer in the working folder.
    deleted: tuple[bytes, ...]

    def document(self, path: str) -> Document | None:
        return next((one for one in self.documents if one.path == path), None)


class Position(Enum):
    """Where a unit is in its document."""

    ROOT = "root"
    INNER = "inner"
    # Not produced yet: listed so that whoever lists the positions already knows them.
    REGION = "region"
    AGGREGATE = "aggregate"


@dataclass(frozen=True)
class Unit:
    """A portion of a document with a stable name."""

    key: str
    position: Position
    kind: Kind
    subtype: str
    # The key of the unit that contains it; None for the root.
    container: str | None
    document: str
    # Start and end, counted in the text of the document with its reserved text
    # hidden; None when the document has no text to show.
    interval: tuple[int, int] | None
    # First and last line, the same as in the file.
    lines: tuple[int, int] | None
    fingerprint: str | None
    producer: str | None
    # False when all its text is reserved: there is nothing of it to show.
    has_text: bool
    # How many characters its text has as it may be shown, and whether it ends with a
    # line end: its size is known without reading it. None and False without text.
    characters: int | None
    ends_with_line_end: bool


@dataclass(frozen=True)
class Replacement:
    """A reserved stretch of a document and what is written in its place."""

    # Counted in the file: it stays in the archive, as it tells how long the text was.
    start: int
    end: int
    placeholder: str

    @property
    def kind(self) -> CandidateKind:
        """Why the stretch is reserved, as its placeholder names it."""
        return kind_named(self.placeholder)


@dataclass(frozen=True)
class ShownText:
    """The text of a unit as it may leave factai: with its reserved text hidden."""

    text: str
    fingerprint: str
    replaced: tuple[Replacement, ...]
    # Line ends the document has after the first placeholder and the text has not:
    # those of a reserved stretch that starts before the unit.
    dropped_after_first: int = 0
