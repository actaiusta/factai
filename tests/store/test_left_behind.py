"""Tests of the archives left behind: those whose repository is no longer at its recorded path."""

import os
import shutil
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import pytest

from factai.store import LeftArchive, archives_left_behind, open_archive
from factai.store.location import archive_id


def folder_of(data_home: Path, git_common_dir: Path) -> Path:
    return data_home / "factai" / "corpora" / archive_id(git_common_dir)


def make_archive(
    data_home: Path, git_common_dir: Path, observed_at: tuple[str, ...] = ()
) -> Path:
    """Create a closed archive with an observation made at each moment; return its folder."""
    open_archive(
        git_common_dir,
        environment={"XDG_DATA_HOME": str(data_home)},
        home=Path("/nonexistent"),
        user_id=os.getuid(),
        created_by="0.1.0",
    ).close()
    folder = folder_of(data_home, git_common_dir)
    connection = sqlite3.connect(folder / "factai.db")
    with connection:
        for number, moment in enumerate(observed_at):
            add_observation(connection, number, moment)
    connection.close()
    return folder


def add_observation(connection: sqlite3.Connection, number: int, moment: str) -> None:
    # Only the columns the survey reads matter; the others hold what fits their type.
    connection.execute(
        "INSERT INTO observations (id, base_identity, run, state, state_structure,"
        " identity, status, created_at, factai_version)"
        " VALUES (?, ?, 1, 's', 'x', '{}', 'complete', ?, '0.1.0')",
        (f"O-{number:012x}", f"base-{number}", moment),
    )


def survey(data_home: Path) -> tuple[LeftArchive, ...]:
    return archives_left_behind(
        environment={"XDG_DATA_HOME": str(data_home)},
        home=Path("/nonexistent"),
        user_id=os.getuid(),
    )


def snapshot(folder: Path) -> dict[str, bytes]:
    """Every file under a folder, by its path, with its bytes."""
    return {
        str(path.relative_to(folder)): path.read_bytes()
        for path in sorted(folder.rglob("*"))
        if path.is_file()
    }


@pytest.fixture
def data_home(tmp_path: Path) -> Path:
    return tmp_path / "data"


def test_archive_of_a_repository_gone_from_its_path_is_listed_with_what_it_holds(
    tmp_path: Path, data_home: Path
) -> None:
    gone = tmp_path / "old-name" / ".git"
    here = tmp_path / "still-here" / ".git"
    here.mkdir(parents=True)
    moments = ("2026-11-02T14:03:59+00:00", "2026-10-30T09:00:00+00:00")
    make_archive(data_home, gone, moments)
    make_archive(data_home, here, moments)

    left = survey(data_home)

    assert left == (
        LeftArchive(
            folder_of(data_home, gone),
            gone,
            2,
            datetime(2026, 11, 2, 14, 3, 59, tzinfo=UTC),
        ),
    )


def test_archive_without_observations_holds_nothing_to_lose_and_is_not_listed(
    tmp_path: Path, data_home: Path
) -> None:
    make_archive(data_home, tmp_path / "status-only" / ".git")

    assert survey(data_home) == ()


def test_most_recently_used_archive_comes_first(
    tmp_path: Path, data_home: Path
) -> None:
    older = tmp_path / "older" / ".git"
    newer = tmp_path / "newer" / ".git"
    make_archive(data_home, older, ("2026-11-01T10:00:00+00:00",))
    make_archive(data_home, newer, ("2026-11-03T10:00:00+00:00",))

    left = survey(data_home)

    assert [archive.git_common_dir for archive in left] == [newer, older]


def test_survey_creates_and_changes_no_file_of_another_archive(
    tmp_path: Path, data_home: Path
) -> None:
    folder = make_archive(
        data_home, tmp_path / "gone" / ".git", ("2026-11-02T14:03:00+00:00",)
    )
    before = snapshot(folder)
    # A closed archive has no journal: opening it with read only access made SQLite
    # create one beside it, and leave it there.
    assert set(before) == {"VERSION", "factai.db", "locks/in-use"}

    left = survey(data_home)

    assert len(left) == 1
    assert snapshot(folder) == before


def test_rows_still_in_the_journal_of_an_archive_open_elsewhere_are_counted(
    tmp_path: Path, data_home: Path
) -> None:
    gone = tmp_path / "gone" / ".git"
    folder = make_archive(data_home, gone, ("2026-11-02T14:03:00+00:00",))
    writer = sqlite3.connect(folder / "factai.db", isolation_level=None)
    try:
        writer.execute("PRAGMA wal_autocheckpoint = 0")
        add_observation(writer, 7, "2026-11-05T08:00:00+00:00")

        (left,) = survey(data_home)
    finally:
        writer.close()

    assert left.observations == 2
    assert left.latest == datetime(2026, 11, 5, 8, 0, tzinfo=UTC)


def test_path_written_in_bytes_that_are_not_utf8_is_listed(data_home: Path) -> None:
    gone = Path(os.fsdecode(b"/nonexistent/caf\xe9/.git"))
    make_archive(data_home, gone, ("2026-11-02T14:03:00+00:00",))

    (left,) = survey(data_home)

    assert os.fsencode(left.git_common_dir) == b"/nonexistent/caf\xe9/.git"


def _symbolic_link(folder: Path, elsewhere: Path) -> None:
    moved = elsewhere / folder.name
    folder.rename(moved)
    folder.symlink_to(moved, target_is_directory=True)


def _writable_by_the_group(folder: Path, elsewhere: Path) -> None:
    folder.chmod(0o770)


def _later_schema(folder: Path, elsewhere: Path) -> None:
    (folder / "VERSION").write_bytes(b"2\n0.9.0\n")


def _unreadable_version(folder: Path, elsewhere: Path) -> None:
    (folder / "VERSION").write_bytes(b"not a version\n")


def _no_version(folder: Path, elsewhere: Path) -> None:
    (folder / "VERSION").unlink()


def _not_a_database(folder: Path, elsewhere: Path) -> None:
    (folder / "factai.db").write_bytes(b"not a database" * 100)


def _no_database(folder: Path, elsewhere: Path) -> None:
    (folder / "factai.db").unlink()


def _database_behind_a_link(folder: Path, elsewhere: Path) -> None:
    moved = elsewhere / "factai.db"
    (folder / "factai.db").rename(moved)
    (folder / "factai.db").symlink_to(moved)


def _no_meta(folder: Path, elsewhere: Path) -> None:
    connection = sqlite3.connect(folder / "factai.db")
    with connection:
        connection.execute("DROP TABLE meta")
    connection.close()


def _relative_path(folder: Path, elsewhere: Path) -> None:
    # Whether a relative path exists depends on the folder the command runs in.
    connection = sqlite3.connect(folder / "factai.db")
    with connection:
        connection.execute("UPDATE meta SET git_common_dir = ?", (b"gone/.git",))
    connection.close()


def _unreadable_moment(folder: Path, elsewhere: Path) -> None:
    connection = sqlite3.connect(folder / "factai.db")
    with connection:
        connection.execute("UPDATE observations SET created_at = 'yesterday'")
    connection.close()


def _moment_without_offset(folder: Path, elsewhere: Path) -> None:
    # Read in the local time zone, it would give another hour on every machine.
    connection = sqlite3.connect(folder / "factai.db")
    with connection:
        connection.execute("UPDATE observations SET created_at = '2026-11-02T14:03:00'")
    connection.close()


def _moment_not_text(folder: Path, elsewhere: Path) -> None:
    connection = sqlite3.connect(folder / "factai.db")
    with connection:
        connection.execute("UPDATE observations SET created_at = 20261102")
    connection.close()


def _a_file(folder: Path, elsewhere: Path) -> None:
    shutil.rmtree(folder)
    folder.write_bytes(b"not an archive")


@pytest.mark.parametrize(
    "spoil",
    [
        _symbolic_link,
        _writable_by_the_group,
        _later_schema,
        _unreadable_version,
        _no_version,
        _not_a_database,
        _no_database,
        _database_behind_a_link,
        _no_meta,
        _relative_path,
        _unreadable_moment,
        _moment_without_offset,
        _moment_not_text,
        _a_file,
    ],
)
def test_archive_that_cannot_be_read_as_this_version_writes_it_is_left_out_silently(
    spoil: object, tmp_path: Path, data_home: Path
) -> None:
    folder = make_archive(
        data_home, tmp_path / "gone" / ".git", ("2026-11-02T14:03:00+00:00",)
    )
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    assert callable(spoil)
    spoil(folder, elsewhere)

    assert survey(data_home) == ()


@pytest.mark.skipif(os.geteuid() == 0, reason="the administrator may open every folder")
def test_repository_whose_path_cannot_be_checked_is_not_said_to_be_gone(
    tmp_path: Path, data_home: Path
) -> None:
    closed = tmp_path / "closed"
    hidden = closed / "project" / ".git"
    hidden.mkdir(parents=True)
    make_archive(data_home, hidden, ("2026-11-02T14:03:00+00:00",))
    closed.chmod(0o000)
    try:
        left = survey(data_home)
    finally:
        closed.chmod(0o700)

    assert left == ()
