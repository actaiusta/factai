"""Tests of opening the archive: created whole, reopened as it was, never altered if unfit."""

import os
import sqlite3
import stat
import threading
from collections.abc import Callable
from pathlib import Path

import pytest

from factai.store import (
    Archive,
    ArchiveCorrupted,
    ArchiveMeta,
    ArchiveMissing,
    ArchiveProblem,
    ArchiveTooNew,
    files,
    open_archive,
)
from factai.store.location import archive_id
from factai.store.tables import meta as meta_table

GIT_COMMON_DIR = Path("/home/anna/project/.git")


@pytest.fixture
def data_home(tmp_path: Path) -> Path:
    return tmp_path / "data"


def folder_of(data_home: Path, git_common_dir: Path = GIT_COMMON_DIR) -> Path:
    return data_home / "factai" / "corpora" / archive_id(git_common_dir)


def open_at(
    data_home: Path,
    git_common_dir: Path = GIT_COMMON_DIR,
    created_by: str = "0.1.0",
) -> Archive:
    return open_archive(
        git_common_dir,
        environment={"XDG_DATA_HOME": str(data_home)},
        home=Path("/nonexistent"),
        user_id=os.getuid(),
        created_by=created_by,
    )


def create(data_home: Path) -> Path:
    """Create an archive, close it and return its folder."""
    open_at(data_home).close()
    return folder_of(data_home)


def change(folder: Path, statement: str) -> None:
    """Run one statement on the database of a closed archive, as another program would."""
    connection = sqlite3.connect(folder / "factai.db")
    with connection:
        connection.execute(statement)
    connection.close()


def test_new_archive_holds_its_version_and_what_it_is_about(data_home: Path) -> None:
    """These files are what a later version of factai must still be able to read."""
    with open_at(data_home, created_by="0.1.0") as archive:
        text = archive.texts.add("kept\n")
    folder = folder_of(data_home)

    assert archive.folder == folder
    assert (folder / "VERSION").read_bytes() == b"1\n0.1.0\n"
    connection = sqlite3.connect(folder / "factai.db")
    rows = connection.execute(
        "SELECT schema, created_by, ids, git_common_dir FROM meta"
    ).fetchall()
    journal_mode = connection.execute("PRAGMA journal_mode").fetchone()[0]
    connection.close()
    assert rows == [(1, "0.1.0", 1, b"/home/anna/project/.git")]
    assert journal_mode == "wal"
    assert (folder / "blobs" / text[:2] / text[2:]).is_file()
    assert stat.S_IMODE((folder / "factai.db").stat().st_mode) == 0o600
    assert stat.S_IMODE((folder / "VERSION").stat().st_mode) == 0o600


def test_reopened_archive_still_names_the_version_that_created_it(
    data_home: Path,
) -> None:
    with open_at(data_home, created_by="0.1.0") as archive:
        assert archive.created

    with open_at(data_home, created_by="0.2.0") as archive:
        assert not archive.created
        assert archive.meta == ArchiveMeta(
            schema=1, created_by="0.1.0", ids=1, git_common_dir=GIT_COMMON_DIR
        )


def test_archive_of_a_repository_whose_path_is_not_utf8_can_be_opened(
    data_home: Path,
) -> None:
    git_common_dir = Path(os.fsdecode(b"/srv/repos/caf\xe9/.git"))
    open_at(data_home, git_common_dir).close()

    with open_at(data_home, git_common_dir) as archive:
        assert archive.meta.git_common_dir == git_common_dir


@pytest.mark.parametrize(
    ("version_file", "readable_since"),
    [
        (b"2\n0.3.0\n", "0.3.0"),
        (b"17\n1.4.0\nsomething a later version added\n", "1.4.0"),
        (b"2\n", None),
        (b"2\n0.3.0 \x1b[31m and more\n", None),
    ],
)
def test_archive_of_a_later_schema_is_refused_without_opening_its_database(
    data_home: Path, version_file: bytes, readable_since: str | None
) -> None:
    """The database is replaced by bytes that are not one: reading it would fail otherwise."""
    folder = create(data_home)
    (folder / "VERSION").write_bytes(version_file)
    (folder / "factai.db").write_bytes(b"written by a later version")
    before = sorted(entry.name for entry in folder.iterdir())

    with pytest.raises(ArchiveTooNew) as caught:
        open_at(data_home)

    assert caught.value.folder == folder
    assert caught.value.schema == int(version_file.split(b"\n")[0])
    assert caught.value.readable_since == readable_since
    assert sorted(entry.name for entry in folder.iterdir()) == before
    assert (folder / "VERSION").read_bytes() == version_file
    assert (folder / "factai.db").read_bytes() == b"written by a later version"


def remove_version(folder: Path) -> None:
    (folder / "VERSION").unlink()


def empty_version(folder: Path) -> None:
    (folder / "VERSION").write_bytes(b"")


def version_in_words(folder: Path) -> None:
    (folder / "VERSION").write_bytes(b"one\n")


def version_zero(folder: Path) -> None:
    (folder / "VERSION").write_bytes(b"0\n")


def version_that_is_not_text(folder: Path) -> None:
    (folder / "VERSION").write_bytes(b"\xff\xfe1\n")


def database_that_is_not_one(folder: Path) -> None:
    (folder / "factai.db").write_bytes(b"not a database, and longer than a header" * 8)


def database_cut_short(folder: Path) -> None:
    content = (folder / "factai.db").read_bytes()
    (folder / "factai.db").write_bytes(content[: len(content) // 2])


def no_meta(folder: Path) -> None:
    change(folder, "DROP TABLE meta")
    change(folder, "CREATE TABLE another_program (id TEXT)")


def empty_meta(folder: Path) -> None:
    change(folder, "DELETE FROM meta")


def meta_twice(folder: Path) -> None:
    change(folder, "INSERT INTO meta SELECT * FROM meta")


def meta_of_a_later_schema(folder: Path) -> None:
    change(folder, "UPDATE meta SET schema = 2")


def meta_of_other_identifiers(folder: Path) -> None:
    change(folder, "UPDATE meta SET ids = 2")


def meta_of_another_repository(folder: Path) -> None:
    change(
        folder,
        "UPDATE meta SET git_common_dir = CAST('/home/eve/project/.git' AS BLOB)",
    )


@pytest.mark.parametrize(
    ("damage", "problem"),
    [
        (remove_version, ArchiveProblem.NO_VERSION),
        (empty_version, ArchiveProblem.UNREADABLE_VERSION),
        (version_in_words, ArchiveProblem.UNREADABLE_VERSION),
        (version_zero, ArchiveProblem.UNREADABLE_VERSION),
        (version_that_is_not_text, ArchiveProblem.UNREADABLE_VERSION),
        (database_that_is_not_one, ArchiveProblem.UNREADABLE_DATABASE),
        (database_cut_short, ArchiveProblem.UNREADABLE_DATABASE),
        (no_meta, ArchiveProblem.NO_META),
        (empty_meta, ArchiveProblem.NO_META),
        (meta_twice, ArchiveProblem.NO_META),
        (meta_of_a_later_schema, ArchiveProblem.VERSIONS_DISAGREE),
        (meta_of_other_identifiers, ArchiveProblem.OTHER_IDENTIFIERS),
        (meta_of_another_repository, ArchiveProblem.OTHER_REPOSITORY),
    ],
)
def test_corrupted_archive_is_refused_and_its_database_left_as_it_is(
    data_home: Path, damage: Callable[[Path], None], problem: ArchiveProblem
) -> None:
    folder = create(data_home)
    damage(folder)
    database = (folder / "factai.db").read_bytes()
    version_file = (folder / "VERSION").exists()

    with pytest.raises(ArchiveCorrupted) as caught:
        open_at(data_home)

    assert (caught.value.folder, caught.value.problem) == (folder, problem)
    assert (folder / "factai.db").read_bytes() == database
    assert (folder / "VERSION").exists() == version_file


def only_the_version_file(folder: Path) -> None:
    (folder / "factai.db").unlink()


def an_empty_database_file(folder: Path) -> None:
    (folder / "factai.db").write_bytes(b"")


@pytest.mark.parametrize("left", [only_the_version_file, an_empty_database_file])
def test_archive_whose_creation_stopped_early_is_completed(
    data_home: Path, left: Callable[[Path], None]
) -> None:
    """A stop between two files must not leave an archive that only a person can repair."""
    folder = create(data_home)
    left(folder)

    with open_at(data_home, created_by="0.1.1") as archive:
        assert archive.meta.created_by == "0.1.1"


def test_archive_whose_tables_could_not_all_be_written_is_completed(
    data_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Tables and their first rows are written as one change: a failure leaves none."""

    def fail(*arguments: object) -> None:
        raise OSError("the disk is full")

    with monkeypatch.context() as patched:
        patched.setattr(meta_table, "write", fail)
        with pytest.raises(OSError, match="the disk is full"):
            open_at(data_home)

    with open_at(data_home) as archive:
        assert archive.meta.created_by == "0.1.0"


def test_archive_created_by_another_process_between_two_looks_is_opened(
    data_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The version file is looked for first: another process can write both files after."""
    read = files.read
    first_look = True

    def read_while_another_process_creates(folder: int, name: str) -> bytes:
        nonlocal first_look
        if not first_look:
            return read(folder, name)
        first_look = False
        try:
            return read(folder, name)
        finally:
            open_at(data_home, created_by="0.1.9").close()

    monkeypatch.setattr(files, "read", read_while_another_process_creates)

    with open_at(data_home, created_by="0.1.0") as archive:
        assert archive.meta.created_by == "0.1.9"


def test_processes_that_create_the_same_archive_together_all_get_it_and_one_made_it(
    data_home: Path,
) -> None:
    creators = [f"0.1.{number}" for number in range(6)]
    start = threading.Barrier(len(creators))
    seen: list[str] = []
    made: list[bool] = []
    failures: list[BaseException] = []

    def create_and_look(created_by: str) -> None:
        try:
            start.wait()
            with open_at(data_home, created_by=created_by) as archive:
                seen.append(archive.meta.created_by)
                made.append(archive.created)
        except BaseException as error:  # noqa: BLE001 - reported by the assertion below
            failures.append(error)

    threads = [threading.Thread(target=create_and_look, args=(c,)) for c in creators]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert failures == []
    assert len(seen) == len(creators)
    assert len(set(seen)) == 1
    assert sorted(made) == [False] * (len(creators) - 1) + [True]


def test_only_one_process_at_a_time_makes_a_new_database(
    data_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two that change the journal mode together can each find the other's lock and stop.

    Measured with SQLite in WAL: 24 processes opening a new archive at once, 20 times,
    gave `database is locked` 21 times in 960 openings.
    """
    from factai.store import archive as archive_module

    inside = 0
    most = 0
    guard = threading.Lock()
    change_mode = archive_module.keep_readers_and_writer_apart

    def counted(connection: sqlite3.Connection) -> None:
        nonlocal inside, most
        with guard:
            inside += 1
            most = max(most, inside)
        try:
            # Long enough for every other thread to arrive, if nothing holds it back.
            threading.Event().wait(0.2)
            change_mode(connection)
        finally:
            with guard:
                inside -= 1

    monkeypatch.setattr(archive_module, "keep_readers_and_writer_apart", counted)
    start = threading.Barrier(6)
    failures: list[BaseException] = []

    def create() -> None:
        try:
            start.wait()
            open_at(data_home, created_by="0.1.0").close()
        except BaseException as error:  # noqa: BLE001 - reported by the assertion below
            failures.append(error)

    threads = [threading.Thread(target=create) for _ in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert failures == []
    assert most == 1


def test_archive_that_is_not_there_is_not_made_when_none_is_to_be_made(
    data_home: Path,
) -> None:
    with pytest.raises(ArchiveMissing) as missing:
        open_archive(
            GIT_COMMON_DIR,
            environment={"XDG_DATA_HOME": str(data_home)},
            home=Path("/nonexistent"),
            user_id=os.getuid(),
            created_by="0.1.0",
            create=False,
        )

    assert missing.value.folder == folder_of(data_home)
    assert not data_home.exists()


def test_archive_that_is_there_opens_as_it_was_when_none_is_to_be_made(
    data_home: Path,
) -> None:
    create(data_home)

    with open_archive(
        GIT_COMMON_DIR,
        environment={"XDG_DATA_HOME": str(data_home)},
        home=Path("/nonexistent"),
        user_id=os.getuid(),
        created_by="0.1.0",
        create=False,
    ) as archive:
        assert not archive.created
        assert archive.meta.git_common_dir == GIT_COMMON_DIR
