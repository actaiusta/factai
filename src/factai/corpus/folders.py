"""The folders of a state: each one that holds a document is named like a unit, by its path."""

from dataclasses import dataclass
from pathlib import PurePosixPath

from .keys import root_key
from .model import State

ROOT_FOLDER = root_key(".")


@dataclass(frozen=True)
class Folder:
    """A folder of the state that holds at least one document, directly or deeper."""

    key: str
    # The key of the folder that holds it; None for the root.
    container: str | None


def folders_of(state: State) -> tuple[Folder, ...]:
    """Return the root, then every folder above a document, in the order of their paths."""
    paths = {
        str(parent)
        for document in state.documents
        for parent in PurePosixPath(document.path).parents
    } - {"."}
    return (
        Folder(ROOT_FOLDER, None),
        *(Folder(root_key(path), folder_holding(path)) for path in sorted(paths)),
    )


def folder_holding(path: str) -> str:
    """Return the key of the folder a document or a folder is in."""
    return root_key(str(PurePosixPath(path).parent))
