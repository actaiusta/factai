"""Tests of where the archive of a repository is kept."""

import hashlib
import os
from pathlib import Path

import pytest

from factai.store.location import archive_id, data_folder

HOME = Path("/home/anna")


@pytest.mark.parametrize(
    ("git_common_dir", "expected"),
    [
        ("/home/anna/old-name/.git", "59d547ad40d91329"),
        ("/home/anna/progetti/caffè/.git", "452ddb1656906244"),
    ],
)
def test_archive_id_of_a_known_path_never_changes(
    git_common_dir: str, expected: str
) -> None:
    """The id names the folder of every archive already written: a new value orphans them."""
    assert archive_id(Path(git_common_dir)) == expected


def test_archive_id_of_a_path_that_is_not_utf8_comes_from_its_bytes() -> None:
    raw = b"/srv/repos/caf\xe9/.git"

    assert archive_id(Path(os.fsdecode(raw))) == hashlib.sha256(raw).hexdigest()[:16]


def test_archive_id_refuses_a_relative_path() -> None:
    """A relative path would give one repository a different id from each starting folder."""
    with pytest.raises(ValueError, match="absolute"):
        archive_id(Path("project/.git"))


def test_data_folder_is_the_absolute_path_in_the_variable() -> None:
    assert data_folder({"XDG_DATA_HOME": "/srv/data"}, HOME) == Path("/srv/data")


@pytest.mark.parametrize(
    "environment",
    [
        {},
        {"XDG_DATA_HOME": ""},
        {"XDG_DATA_HOME": "data"},
        {"XDG_DATA_HOME": "./data"},
        {"XDG_DATA_HOME": "../data"},
        {"XDG_DATA_HOME": "~/data"},
    ],
)
def test_data_folder_ignores_a_variable_that_is_not_an_absolute_path(
    environment: dict[str, str],
) -> None:
    """A relative value would resolve inside the folder the command starts from."""
    assert data_folder(environment, HOME) == HOME / ".local" / "share"
