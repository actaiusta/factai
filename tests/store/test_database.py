"""Tests of the database of the archive: where it is opened and how changes are kept."""

import os
import sqlite3
import threading
from collections.abc import Iterator
from pathlib import Path

import pytest

from factai.store import ArchiveFolderRefused, FolderRefusal
from factai.store import database as database_module
from factai.store.database import Database, open_database
from factai.store.folders import OwnedFolder, open_archive_folder

GIT_COMMON_DIR = Path("/home/anna/project/.git")


def open_folder(data_home: Path) -> OwnedFolder:
    return open_archive_folder(
        GIT_COMMON_DIR,
        environment={"XDG_DATA_HOME": os.fsdecode(data_home)},
        home=Path("/nonexistent"),
        user_id=os.getuid(),
    )


@pytest.fixture
def folder(tmp_path: Path) -> Iterator[OwnedFolder]:
    with open_folder(tmp_path / "data") as opened:
        yield opened


@pytest.fixture
def database(folder: OwnedFolder) -> Iterator[Database]:
    opened = open_database(folder)
    with opened.transaction() as connection:
        connection.execute("CREATE TABLE states (id TEXT PRIMARY KEY)")
        connection.execute(
            "CREATE TABLE documents (state TEXT NOT NULL REFERENCES states (id), path TEXT)"
        )
    yield opened
    opened.close()


def rows(folder: OwnedFolder, table: str) -> list[tuple[object, ...]]:
    """Read a table as another process would, through a connection of its own."""
    connection = sqlite3.connect(folder.path / "factai.db")
    try:
        return connection.execute(f"SELECT * FROM {table}").fetchall()  # noqa: S608
    finally:
        connection.close()


def test_row_that_refers_to_a_missing_row_is_refused(database: Database) -> None:
    with pytest.raises(sqlite3.IntegrityError), database.transaction() as connection:
        connection.execute("INSERT INTO documents VALUES ('S-missing', 'a.py')")


def test_change_that_fails_halfway_keeps_none_of_its_rows(
    folder: OwnedFolder, database: Database
) -> None:
    """An observation is written whole or not at all."""
    with pytest.raises(RuntimeError), database.transaction() as connection:
        connection.execute("INSERT INTO states VALUES ('S-1')")
        connection.execute("INSERT INTO documents VALUES ('S-1', 'a.py')")
        raise RuntimeError("stopped before the end")

    assert rows(folder, "states") == []
    assert rows(folder, "documents") == []


def test_change_is_visible_to_other_processes_only_once_complete(
    folder: OwnedFolder, database: Database
) -> None:
    with database.transaction() as connection:
        connection.execute("INSERT INTO states VALUES ('S-1')")
        assert rows(folder, "states") == []

    assert rows(folder, "states") == [("S-1",)]


def test_second_writer_waits_for_the_first_instead_of_failing(
    folder: OwnedFolder, database: Database
) -> None:
    writing = threading.Event()
    release = threading.Event()

    def write_slowly() -> None:
        other = open_database(folder)
        with other.transaction() as connection:
            connection.execute("INSERT INTO states VALUES ('S-first')")
            writing.set()
            release.wait(timeout=5)
        other.close()

    first = threading.Thread(target=write_slowly)
    first.start()
    writing.wait(timeout=5)
    threading.Timer(0.3, release.set).start()

    with database.transaction() as connection:
        connection.execute("INSERT INTO states VALUES ('S-second')")
    first.join()

    assert sorted(rows(folder, "states")) == [("S-first",), ("S-second",)]


@pytest.mark.parametrize(
    "last",
    [pytest.param(b"caf\xc3\xa9", id="utf8"), pytest.param(b"caf\xe9", id="not-utf8")],
)
def test_database_is_opened_where_the_folder_is_whatever_its_path_contains(
    tmp_path: Path, names_beyond_utf8: bool, last: bytes
) -> None:
    """A path is not an address: `#`, `?` and `%41` must reach the file system as they are."""
    if not names_beyond_utf8 and last == b"caf\xe9":
        pytest.skip("this file system takes only names in UTF-8")
    data_home = os.fsencode(tmp_path) + b"/data with space #1?%41/" + last

    with open_folder(Path(os.fsdecode(data_home))) as folder:
        open_database(folder).close()

        assert (folder.path / "factai.db").is_file()
    assert os.listdir(os.fsencode(tmp_path)) == [b"data with space #1?%41"]


@pytest.mark.parametrize("planted_has_a_database", [False, True])
def test_database_of_a_folder_put_in_place_of_the_checked_one_is_never_used(
    tmp_path: Path,
    folder: OwnedFolder,
    monkeypatch: pytest.MonkeyPatch,
    planted_has_a_database: bool,
) -> None:
    """Between the check of the folder and the opening of the file the path can change."""
    planted = tmp_path / "planted"
    planted.mkdir(mode=0o700)
    if planted_has_a_database:
        other = sqlite3.connect(planted / "factai.db")
        other.execute("CREATE TABLE meta (schema)")
        other.close()
    connect = sqlite3.connect

    def swap_then_connect(*arguments: object, **options: object) -> sqlite3.Connection:
        folder.path.rename(folder.path.with_name("original"))
        planted.rename(folder.path)
        return connect(*arguments, **options)  # type: ignore[call-overload]

    monkeypatch.setattr(database_module.sqlite3, "connect", swap_then_connect)

    with pytest.raises(ArchiveFolderRefused) as caught:
        open_database(folder)

    assert (caught.value.folder, caught.value.refusal) == (
        folder.path,
        FolderRefusal.REPLACED,
    )
    left_in_planted = ["factai.db"] if planted_has_a_database else []
    assert [entry.name for entry in folder.path.iterdir()] == left_in_planted
