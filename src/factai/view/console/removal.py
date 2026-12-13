"""`factai rm` in the console: what would be removed, and what was."""

import math
from collections.abc import Mapping, Sequence
from datetime import datetime
from pathlib import Path
from typing import Protocol

from factai.knowledge import ObservationRemoval
from factai.view.names import without_home
from factai.view.terminal import on_one_line
from factai.view.text import minute_written, started

from .left_behind import archive_line
from .lines import LABEL_WIDTH, Line, Piece, Style, indented, joined, labelled

# Between the parts of the line of an observation, as in the index of findings.
_COLUMNS = "   "
_KILOBYTE = 1_000
_MEGABYTE = 1_000_000

NO_ARCHIVE = "No archive for this repository."
NONE_GONE = "No archive whose repository is gone."
NOTHING_REMOVED = "Nothing removed."


class ArchiveToRemove(Protocol):
    @property
    def folder(self) -> Path: ...

    @property
    def repository(self) -> Path: ...

    @property
    def observations(self) -> int | None: ...

    @property
    def findings(self) -> int | None: ...

    @property
    def bytes(self) -> int: ...

    @property
    def latest(self) -> datetime | None: ...


class _AsLeft:
    """An archive whose repository is gone, as the note on a new archive shows it."""

    def __init__(self, archive: ArchiveToRemove) -> None:
        self.folder = archive.folder
        self.git_common_dir = archive.repository
        self.observations = archive.observations or 0
        self.latest = archive.latest


def archive_lines(archive: ArchiveToRemove, home: Path) -> list[Line]:
    """The folder of the archive, then what it holds."""
    held: list[Line] = []
    if archive.observations is not None and archive.findings is not None:
        held.append((Piece(_counted(archive.observations, "observation")),))
        held.append((Piece(_counted(archive.findings, "finding")),))
    held.append((Piece(size_text(archive.bytes)),))
    return [
        labelled("Archive", _folder(archive.folder, home)),
        labelled("Holds", *joined(held)),
    ]


def gone_lines(archives: Sequence[ArchiveToRemove], home: Path) -> list[Line]:
    """The archives whose repository is gone, each on its line, every one of them."""
    return [
        (Piece("Archives whose repository is no longer at its recorded path:"),),
        *(archive_line(_AsLeft(archive), home) for archive in archives),
    ]


def removed_folder_line(folder: Path, home: Path) -> Line:
    return (Piece("Removed "), _folder(folder, home))


def removed_count_line(count: int) -> Line:
    return (Piece(f"Removed {_counted(count, 'archive')}."),)


def archive_question(count: int) -> str:
    """The question asked before the archives are removed, on the line of the answer."""
    if count == 1:
        return (
            "Remove it? Its observations, findings and kept texts cannot be"
            " recovered. [y/N] "
        )
    return (
        "Remove them? Their observations, findings and kept texts cannot be"
        " recovered. [y/N] "
    )


def size_text(size: int) -> str:
    """Kilobytes rounded up below a megabyte, megabytes with one decimal from there."""
    if size < _MEGABYTE:
        return f"{math.ceil(size / _KILOBYTE)} KB"
    return f"{size / _MEGABYTE:.1f} MB"


def _folder(folder: Path, home: Path) -> Piece:
    # A path can hold any character but the null one: a line break would add a line.
    return Piece(on_one_line(without_home(folder, home)), Style.PLACE)


def _counted(count: int, word: str) -> str:
    return f"{count} {word}" if count == 1 else f"{count} {word}s"


def observation_lines(
    removal: ObservationRemoval, names: Mapping[str, str]
) -> list[Line]:
    """The observation as the index of findings writes it, what goes with it, what stays.

    ``names`` gives the written form of each name of observation and of finding.
    """
    observation = removal.observation
    name = names[observation.id]
    texts = _counted(len(removal.texts), "kept text")
    lines: list[Line] = [
        (
            Piece(name, Style.NAME),
            Piece(" " * max(1, LABEL_WIDTH - len(name))),
            Piece(minute_written(observation.created_at) + _COLUMNS),
            Piece(f'"{started(observation.identity.asked.question)}"'),
        ),
        labelled(
            "Removes",
            *joined(
                [
                    (Piece(_counted(removal.claims, "claim")),),
                    (Piece(_counted(removal.readings, "reading")),),
                    (
                        Piece(
                            f"{texts} no other observation uses"
                            f" ({size_text(removal.text_bytes)})"
                        ),
                    ),
                ]
            ),
        ),
    ]
    stated: list[tuple[Piece, ...]] = []
    if removal.findings_gone:
        stated.append(
            (
                *_names(removal.findings_gone, names),
                Piece(": gone, no other support"),
            )
        )
    stated.extend(
        (
            Piece(names[kept.finding], Style.NAME),
            Piece(": stays, supported by "),
            *_names(kept.supported_by, names),
        )
        for kept in removal.findings_kept
    )
    if not stated:
        return [*lines, labelled("Findings", Piece("none"))]
    lines.append(labelled("Findings", *stated[0]))
    lines.extend(indented(*pieces) for pieces in stated[1:])
    return lines


def removed_observation_line(name: str) -> Line:
    return (Piece("Removed "), Piece(name, Style.NAME), Piece("."))


OBSERVATION_QUESTION = (
    "Remove it? The observation and its kept texts cannot be recovered. [y/N] "
)


def _names(names: Sequence[str], shortest: Mapping[str, str]) -> list[Piece]:
    pieces: list[Piece] = []
    for number, name in enumerate(names):
        if number:
            pieces.append(Piece(", "))
        pieces.append(Piece(shortest[name], Style.NAME))
    return pieces
