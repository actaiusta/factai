"""Tests of the lines of `factai rm`: sizes, and an archive whose counts are not known."""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import pytest

from factai.view.console import archive_lines, plain
from factai.view.console.removal import size_text


@dataclass(frozen=True)
class Described:
    folder: Path
    repository: Path
    observations: int | None
    findings: int | None
    bytes: int
    latest: datetime | None = None


@pytest.mark.parametrize(
    ("size", "written"),
    [
        (0, "0 KB"),
        (1, "1 KB"),
        (1_000, "1 KB"),
        (1_001, "2 KB"),
        (999_999, "1000 KB"),
        (1_000_000, "1.0 MB"),
        (4_200_000, "4.2 MB"),
    ],
)
def test_sizes_are_kilobytes_rounded_up_then_megabytes(size: int, written: str) -> None:
    assert size_text(size) == written


def test_one_of_each_is_singular() -> None:
    archive = Described(Path("/data/a"), Path("/r/.git"), 1, 1, 10)

    assert plain(archive_lines(archive, Path("/home/anna"))) == (
        "Archive    /data/a\nHolds      1 observation · 1 finding · 1 KB\n"
    )


def test_an_archive_whose_counts_are_not_known_holds_its_size() -> None:
    archive = Described(Path("/home/anna/data/a"), Path("/r/.git"), None, None, 2_500)

    assert plain(archive_lines(archive, Path("/home/anna"))) == (
        "Archive    ~/data/a\nHolds      3 KB\n"
    )
