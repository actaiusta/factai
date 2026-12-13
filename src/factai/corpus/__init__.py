"""The corpus: the state of a repository, its documents, their units and their text.

Text leaves this package only with its reserved stretches hidden.
"""

from .abbreviations import Names, names_of
from .analysis.documents import AnalysisFailed, Limits
from .canonical import (
    bytes_fingerprint,
    canonical_text,
    derived_identifier,
    fingerprint_of,
    text_fingerprint,
)
from .folders import ROOT_FOLDER, Folder, folder_holding, folders_of
from .git import Git, GitFailed, GitNotFound
from .hiding import hidden_form, hidden_line
from .identity import rules_fingerprint, structure_fingerprint
from .indexing import index
from .keys import abbreviates, path_of, without_source
from .listing import UnexpectedGitOutput
from .model import (
    Document,
    Exclusion,
    FormatReason,
    NonDocument,
    NotDocument,
    PathStatus,
    Position,
    Replacement,
    ShownText,
    State,
    Unit,
)
from .obscuring import offset_in_stretch, offset_in_text, placeholders_in
from .reading import NothingToShow, StateReader, offset_in_document
from .recorded import StateUnreadable, recorded_state
from .repository import (
    GitFolderRefusal,
    GitFolderRefused,
    NotARepository,
    Repository,
    RepositoryProblem,
    open_repository,
)
from .working import WorkingFileUnreadable

__all__ = [
    "ROOT_FOLDER",
    "AnalysisFailed",
    "Document",
    "Exclusion",
    "Folder",
    "FormatReason",
    "Git",
    "GitFailed",
    "GitFolderRefusal",
    "GitFolderRefused",
    "GitNotFound",
    "Limits",
    "Names",
    "NonDocument",
    "NotARepository",
    "NotDocument",
    "NothingToShow",
    "PathStatus",
    "Position",
    "Replacement",
    "Repository",
    "RepositoryProblem",
    "ShownText",
    "State",
    "StateReader",
    "StateUnreadable",
    "UnexpectedGitOutput",
    "Unit",
    "WorkingFileUnreadable",
    "abbreviates",
    "bytes_fingerprint",
    "canonical_text",
    "derived_identifier",
    "fingerprint_of",
    "folder_holding",
    "folders_of",
    "hidden_form",
    "hidden_line",
    "index",
    "names_of",
    "offset_in_document",
    "offset_in_stretch",
    "offset_in_text",
    "open_repository",
    "path_of",
    "placeholders_in",
    "recorded_state",
    "rules_fingerprint",
    "structure_fingerprint",
    "text_fingerprint",
    "without_source",
]
