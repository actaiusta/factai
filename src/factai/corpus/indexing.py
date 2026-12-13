"""The state of a repository, worked out from git and from the working folder.

Every command starts here: all the files are read, what was already computed of
their content is taken from the archive, and only the rest is computed.
"""

import hashlib
import json
import os
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from factai.packs import INCLUDED_RULES_VERSION, TEXT, format_of
from factai.store import Archive
from factai.store.tables import documents as document_tables
from factai.store.tables import states as state_tables
from factai.store.tables.documents import StoredDetection, StoredObscuring
from factai.store.tables.states import StoredState

from .analysis.documents import Analysis, Detection, Limits, Subject, analyse
from .canonical import canonical_text, text_fingerprint
from .documents import Excluded, judge
from .git import Git
from .identity import (
    NOT_READABLE,
    path_status,
    rules_fingerprint,
    state_identifier,
    uncommitted_fingerprint,
)
from .listing import committed_files, index_paths, untracked_paths
from .model import (
    Document,
    FormatReason,
    NonDocument,
    NotDocument,
    PathStatus,
    State,
)
from .recorded import state_files
from .repository import Repository
from .working import Missing, WorkingFolder

# Documents written to the archive in one change: an indexing that is interrupted
# keeps what it has done so far.
_KEPT_TOGETHER = 256
# States no observation refers to are kept only while they are among the last indexed.
_STATES_KEPT = 8


@dataclass(frozen=True)
class _Read:
    """A document that is read: what the archive is asked about, and its text."""

    path: str
    status: PathStatus | None
    bytes_fingerprint: str
    format: str
    producer: str
    text: str


def index(
    repository: Repository,
    archive: Archive,
    git: Git,
    *,
    now: Callable[[], datetime],
    limits: Limits = Limits(),  # noqa: B008 - a frozen value
    processes: int | None = None,
) -> State:
    """Return the state the repository is in, analysing what the archive does not know.

    ``now`` gives the time a state is recorded with; ``processes`` is how many
    documents are analysed at once, by default one for each processor available.
    """
    settled = _Settling(archive, limits, processes or _processors())
    committed = committed_files(git, repository.root)
    paths = set(committed)
    paths |= index_paths(git, repository.root)
    paths |= untracked_paths(git, repository.root)
    documents: dict[str, Document] = {}
    non_documents = []
    deleted = []
    waiting: list[_Read] = []
    with WorkingFolder(repository.root, repository.object_format) as folder:
        for path in sorted(paths):
            found = folder.read(path)
            in_the_commit = committed.get(path)
            if isinstance(found, Missing) and in_the_commit is None:
                # Only in the index: neither of the commit nor of the working folder.
                continue
            status = path_status(in_the_commit, found, repository.object_format)
            if status is PathStatus.DELETED:
                deleted.append(path)
                continue
            verdict = judge(path, found)
            if isinstance(verdict, NotDocument):
                non_documents.append(NonDocument(path, verdict, status))
                continue
            if isinstance(verdict, Excluded):
                documents[verdict.path] = _excluded(verdict, status)
                continue
            first_line = verdict.text.partition("\n")[0]
            made_by = format_of(verdict.path, first_line)
            read = _Read(
                verdict.path,
                status,
                verdict.bytes_fingerprint,
                made_by.name,
                made_by.producer,
                verdict.text,
            )
            known = settled.known(read)
            if known is None:
                waiting.append(read)
            else:
                documents[read.path] = known
    # The changed documents first: the identity of the state needs only them.
    changed = [read for read in waiting if read.status is not None]
    documents.update(settled.settle(changed))
    uncommitted = uncommitted_fingerprint(
        _changes(documents.values(), non_documents, deleted)
    )
    identifier = state_identifier(repository.revision, uncommitted)
    with archive.lock(_lock_name(identifier)):
        # Another process may have indexed this state while this one waited.
        documents.update(
            settled.settle([read for read in waiting if read.status is None])
        )
        state = State(
            id=identifier,
            revision=repository.revision,
            uncommitted=uncommitted,
            object_format=repository.object_format,
            documents=tuple(documents[path] for path in sorted(documents)),
            non_documents=tuple(non_documents),
            deleted=tuple(deleted),
        )
        _record(state, archive, now)
    return state


class _Settling:
    """Gives each document that is read its place in the state, computing what is missing."""

    def __init__(self, archive: Archive, limits: Limits, processes: int) -> None:
        self._archive = archive
        self._limits = limits
        self._processes = processes
        self._rules = rules_fingerprint()

    def known(self, read: _Read) -> Document | None:
        """Return the document if the archive holds its hidden form for the current rules."""
        with self._archive.database.reading() as connection:
            kept = document_tables.read_obscuring(
                connection,
                read.bytes_fingerprint,
                read.path.encode("utf-8"),
                read.producer,
                self._rules,
            )
        return None if kept is None else self._document(read, kept)

    def settle(self, reads: Sequence[_Read]) -> dict[str, Document]:
        """Return the documents, by path, after analysing those the archive does not know."""
        documents = {}
        subjects = []
        by_path = {}
        for read in reads:
            known = self.known(read)
            if known is not None:
                documents[read.path] = known
                continue
            by_path[read.path] = read
            subjects.append(self._subject(read))
        fresh: list[tuple[_Read, Analysis, StoredObscuring]] = []
        for analysis in analyse(subjects, self._limits, self._processes):
            read = by_path[analysis.subject.path]
            kept = self._kept(analysis)
            fresh.append((read, analysis, kept))
            documents[read.path] = self._document(read, kept)
            if len(fresh) >= _KEPT_TOGETHER:
                self._write(fresh)
                fresh.clear()
        self._write(fresh)
        return documents

    def _subject(self, read: _Read) -> Subject:
        """Return a document to analyse, with what the archive knows of its content."""
        texts = self._archive.texts
        structure = None
        with self._archive.database.reading() as connection:
            if read.format != TEXT.name:
                kept = document_tables.read_structure(
                    connection, read.bytes_fingerprint, read.producer
                )
                structure = None if kept is None else texts.read(kept)
            found = document_tables.read_detection(
                connection, text_fingerprint(read.text), INCLUDED_RULES_VERSION
            )
        detection = None
        if found is not None:
            detection = Detection(
                found.succeeded,
                tuple((s, e, k) for s, e, k in _read_candidates(found.candidates)),
            )
        return Subject(read.path, read.text, read.format, structure, detection)

    def _kept(self, analysis: Analysis) -> StoredObscuring:
        """Keep the texts of an analysis and return the row that names them."""
        obscured = analysis.obscured
        if obscured is None:
            # Not readable: nothing of its text is kept, not even hidden.
            return StoredObscuring(TEXT.name, None, False, None, None, None)
        texts = self._archive.texts
        return StoredObscuring(
            format=obscured.format,
            format_reason=obscured.reason,
            readable=True,
            obscured_fingerprint=obscured.fingerprint,
            text=texts.add(obscured.text),
            units=texts.add(obscured.units),
        )

    def _write(self, fresh: Iterable[tuple[_Read, Analysis, StoredObscuring]]) -> None:
        texts = self._archive.texts
        rows = [
            (
                read,
                None
                if analysis.new_structure is None
                else texts.add(analysis.new_structure),
                analysis.new_detection,
                kept,
            )
            for read, analysis, kept in fresh
        ]
        if not rows:
            return
        with self._archive.database.transaction() as connection:
            for read, structure, detection, kept in rows:
                if structure is not None:
                    document_tables.write_structure(
                        connection, read.bytes_fingerprint, read.producer, structure
                    )
                if detection is not None:
                    document_tables.write_detection(
                        connection,
                        text_fingerprint(read.text),
                        INCLUDED_RULES_VERSION,
                        StoredDetection(
                            detection.succeeded,
                            canonical_text([list(one) for one in detection.found]),
                        ),
                    )
                document_tables.write_obscuring(
                    connection,
                    read.bytes_fingerprint,
                    read.path.encode("utf-8"),
                    read.producer,
                    self._rules,
                    kept,
                )

    def _document(self, read: _Read, kept: StoredObscuring) -> Document:
        reason = kept.format_reason
        return Document(
            path=read.path,
            bytes_fingerprint=read.bytes_fingerprint,
            status=read.status,
            exclusion=None,
            format=kept.format,
            format_reason=None if reason is None else FormatReason(reason),
            readable=kept.readable,
            obscured_fingerprint=kept.obscured_fingerprint,
            producer=read.producer,
            rules_fingerprint=self._rules,
        )


def _excluded(excluded: Excluded, status: PathStatus | None) -> Document:
    return Document(
        path=excluded.path,
        bytes_fingerprint=excluded.bytes_fingerprint,
        status=status,
        exclusion=excluded.exclusion,
        format=TEXT.name,
        format_reason=None,
        readable=False,
        obscured_fingerprint=None,
        producer=None,
        rules_fingerprint=None,
    )


def _changes(
    documents: Iterable[Document],
    non_documents: Iterable[NonDocument],
    deleted: Iterable[bytes],
) -> list[tuple[bytes, PathStatus, str | None]]:
    """Return the changes not committed, each with what stands for its content."""
    changes: list[tuple[bytes, PathStatus, str | None]] = [
        (path, PathStatus.DELETED, None) for path in deleted
    ]
    for other in non_documents:
        if other.status is not None:
            changes.append((other.path, other.status, other.reason.value))
    for document in documents:
        if document.status is None:
            continue
        if document.exclusion is not None:
            content = document.exclusion.value
        elif not document.readable or document.obscured_fingerprint is None:
            content = NOT_READABLE
        else:
            content = document.obscured_fingerprint
        changes.append((document.path.encode("utf-8"), document.status, content))
    return changes


def _record(state: State, archive: Archive, now: Callable[[], datetime]) -> None:
    """Write the state in the archive, unless it is there already as it is now."""
    files = state_files(state)
    with archive.database.reading() as connection:
        recorded = state_tables.read_state(connection, state.id)
        if recorded is not None and (
            state_tables.read_state_files(connection, state.id) == files
        ):
            return
    moment = now().astimezone(UTC).isoformat(timespec="seconds")
    described = StoredState(
        state.id, state.revision, state.uncommitted, state.object_format, moment
    )
    with archive.database.transaction() as connection:
        # A version of factai that reads a file differently finds the state recorded
        # as it was read before: what is recorded follows what is read now.
        state_tables.write_state(connection, described, files)
        state_tables.forget_unused_states(connection, _STATES_KEPT, state.id)


def _read_candidates(written: str) -> list[tuple[int, int, str]]:
    return [(start, end, kind) for start, end, kind in json.loads(written)]


def _lock_name(identifier: str) -> str:
    # The identifier is longer than the name of a lock may be, and holds a `+`.
    return f"state-{hashlib.sha256(identifier.encode('ascii')).hexdigest()[:32]}"


def _processors() -> int:
    """Return how many processors this process may use, which a container may limit."""
    if hasattr(os, "sched_getaffinity"):
        return len(os.sched_getaffinity(0))
    return os.cpu_count() or 1
