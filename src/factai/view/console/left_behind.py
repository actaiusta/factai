"""The note on a new archive about the archives a moved repository may have left behind."""

from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

from factai.view.names import without_home
from factai.view.terminal import on_one_line

from .lines import Line, Piece, Style

# As many as the candidates of an abbreviation: the rest are counted.
_MOST = 20


class LeftArchive(Protocol):
    @property
    def folder(self) -> Path: ...

    @property
    def git_common_dir(self) -> Path: ...

    @property
    def observations(self) -> int: ...

    @property
    def latest(self) -> datetime | None: ...


def left_behind_lines(archives: Sequence[LeftArchive], home: Path) -> list[Line]:
    """The note, most recently used first; no line when no archive was left behind."""
    if not archives:
        return []
    lines: list[Line] = [
        (
            Piece(
                "factai: new archive for this repository."
                " Archives whose repository is no longer at its recorded path:"
            ),
        )
    ]
    lines.extend(archive_line(archive, home) for archive in archives[:_MOST])
    if len(archives) > _MOST:
        lines.append((Piece(f"  … {len(archives) - _MOST} more", Style.QUIET),))
    lines.append(
        (
            Piece(
                "Their findings stay there and come back if the repository returns"
                " to that path; factai rm --gone forgets them."
            ),
        )
    )
    return lines


def archive_line(archive: LeftArchive, home: Path) -> Line:
    """The folder, the recorded git folder, the observations and when the last was made."""
    count = archive.observations
    counted = f"  {count} observation{'' if count == 1 else 's'}"
    if archive.latest is not None:
        moment = archive.latest.astimezone(UTC).strftime("%Y-%m-%d %H:%M UTC")
        counted += f", last {moment}"
    return (
        Piece("  "),
        # A path can hold any character but the null one: a line break would add a line.
        Piece(on_one_line(without_home(archive.folder, home)), Style.PLACE),
        Piece("  "),
        Piece(on_one_line(str(archive.git_common_dir)), Style.PLACE),
        Piece(counted),
    )
