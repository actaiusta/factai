"""A state as the archive records it: written from the state read, and given back from it."""

import sqlite3

from factai.store import Archive
from factai.store.tables import documents as document_tables
from factai.store.tables import states as state_tables
from factai.store.tables.states import StoredStateFile

from .model import (
    Document,
    Exclusion,
    FormatReason,
    NonDocument,
    NotDocument,
    PathStatus,
    State,
)


class StateUnreadable(Exception):
    """The archive records a state it cannot give back whole."""

    def __init__(self, state: str) -> None:
        super().__init__(state)
        self.state = state


def state_files(state: State) -> tuple[StoredStateFile, ...]:
    """Return the rows of a state, in the order of their paths."""
    files = [
        StoredStateFile(path, path_status=PathStatus.DELETED.value)
        for path in state.deleted
    ]
    files += [
        StoredStateFile(
            other.path,
            not_document=other.reason.value,
            path_status=_value(other.status),
        )
        for other in state.non_documents
    ]
    files += [
        StoredStateFile(
            path=document.path.encode("utf-8"),
            bytes_fingerprint=document.bytes_fingerprint,
            obscured_fingerprint=document.obscured_fingerprint,
            format=document.format,
            format_reason=_value(document.format_reason),
            exclusion=_value(document.exclusion),
            readable=document.readable,
            path_status=_value(document.status),
        )
        for document in state.documents
    ]
    return tuple(sorted(files, key=lambda file: file.path))


def recorded_state(archive: Archive, state: str) -> State | None:
    """Return a state as the archive records it now, or None; raise StateUnreadable.

    From the archive alone: the files of that moment may no longer be in the folder.
    The producer and the rules of a document are those that gave it its recorded
    hidden form; two that give the same form read it the same way.
    """
    with archive.database.reading() as connection:
        stored = state_tables.read_state(connection, state)
        if stored is None:
            return None
        files = state_tables.read_state_files(connection, state)
        try:
            documents = []
            non_documents = []
            deleted = []
            for file in files:
                status = _status(file.path_status)
                if status is PathStatus.DELETED:
                    deleted.append(file.path)
                elif file.not_document is not None:
                    non_documents.append(
                        NonDocument(file.path, NotDocument(file.not_document), status)
                    )
                else:
                    documents.append(_document(connection, file, status))
        except (ValueError, LookupError, TypeError):
            # Not chained: the error may hold a path of the corpus.
            raise StateUnreadable(state) from None
    return State(
        id=stored.id,
        revision=stored.revision,
        uncommitted=stored.uncommitted,
        object_format=stored.object_format,
        documents=tuple(documents),
        non_documents=tuple(non_documents),
        deleted=tuple(deleted),
    )


def _document(
    connection: sqlite3.Connection, file: StoredStateFile, status: PathStatus | None
) -> Document:
    if file.bytes_fingerprint is None or file.format is None or file.readable is None:
        raise ValueError("not a document")
    exclusion = None if file.exclusion is None else Exclusion(file.exclusion)
    producer = rules = None
    if exclusion is None:
        hidden_by = document_tables.read_hidden_by(
            connection,
            file.bytes_fingerprint,
            file.path,
            file.obscured_fingerprint,
        )
        producer, rules = hidden_by[0]
    return Document(
        path=file.path.decode("utf-8"),
        bytes_fingerprint=file.bytes_fingerprint,
        status=status,
        exclusion=exclusion,
        format=file.format,
        format_reason=None
        if file.format_reason is None
        else FormatReason(file.format_reason),
        readable=file.readable,
        obscured_fingerprint=file.obscured_fingerprint,
        producer=producer,
        rules_fingerprint=rules,
    )


def _status(written: str | None) -> PathStatus | None:
    return None if written is None else PathStatus(written)


def _value(named: PathStatus | FormatReason | Exclusion | None) -> str | None:
    return None if named is None else named.value
