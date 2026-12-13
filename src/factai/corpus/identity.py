"""The identity of a state: its commit, and a fingerprint of the changes not committed."""

import hashlib
from collections.abc import Iterable

from factai.packs import INCLUDED_RULES_VERSION

from .canonical import fingerprint_of
from .listing import LINK_MODE, SUBMODULE_MODE, Committed
from .model import PathStatus, State
from .working import Content, Folder, Found, Link, Missing

# In the place of a fingerprint, for a document whose reserved text could not be found.
NOT_READABLE = "not readable"


def rules_fingerprint() -> str:
    """Return the fingerprint of the rules that say which text is reserved.

    The rules of a team and of a user do not exist yet: their place is kept, so the
    fingerprint will change only when one of them is given.
    """
    return fingerprint_of(
        {"included": INCLUDED_RULES_VERSION, "team": None, "user": None}
    )


def path_status(
    committed: Committed | None, found: Found, object_format: str
) -> PathStatus | None:
    """Return how a path that is in the commit or in the working folder differs from the commit."""
    if isinstance(found, Missing):
        return PathStatus.DELETED
    if committed is None:
        return PathStatus.ADDED
    if isinstance(found, Folder):
        # A submodule is a folder, and factai does not look into it; a folder where
        # the commit has a file means the file is gone.
        return None if committed.mode == SUBMODULE_MODE else PathStatus.DELETED
    if isinstance(found, Content):
        was_a_file = committed.mode not in (LINK_MODE, SUBMODULE_MODE)
        same = was_a_file and found.git_id == committed.object_id
    elif isinstance(found, Link):
        # Git records of a link the path it points to; the link is not followed.
        same = committed.mode == LINK_MODE and (
            _blob_id(found.target, object_format) == committed.object_id
        )
    else:
        same = False
    return None if same else PathStatus.MODIFIED


def uncommitted_fingerprint(
    changes: Iterable[tuple[bytes, PathStatus, str | None]],
) -> str | None:
    """Return the fingerprint of the changes not committed, or None if there are none.

    Each change is a path, how it differs from the commit, and what stands for its
    content: never the bytes, which a fingerprint would let anyone find by trial.
    """
    listed = [
        # A path that is not valid UTF-8 is written with its odd bytes as `\\xNN`.
        [path.decode("utf-8", errors="backslashreplace"), status.value, content]
        for path, status, content in sorted(changes, key=lambda change: change[0])
    ]
    return fingerprint_of(listed) if listed else None


def structure_fingerprint(state: State) -> str:
    """Return the fingerprint of how a state is read: what is read of each document.

    The identifier of a state names its files; this names what factai makes of them,
    which another version or other rules may make differently.
    """
    return fingerprint_of(
        [
            [
                document.path,
                document.exclusion.value
                if document.exclusion is not None
                else document.obscured_fingerprint or NOT_READABLE,
            ]
            for document in state.documents
        ]
    )


def state_identifier(revision: str, uncommitted: str | None) -> str:
    return revision if uncommitted is None else f"{revision}+{uncommitted}"


def _blob_id(content: bytes, object_format: str) -> str:
    """Return the name git gives a content, computed here: no git command reads it."""
    header = b"blob %d\0" % len(content)
    return hashlib.new(object_format, header + content).hexdigest()
