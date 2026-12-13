"""Tests of the locks between processes that work on the same archive."""

import fcntl
import os
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from factai.store import Archive, open_archive
from factai.store import locks as locks_module
from factai.store.archive import IN_USE_LOCK

GIT_COMMON_DIR = Path("/home/anna/project/.git")
WAIT = 5.0


@pytest.fixture
def data_home(tmp_path: Path) -> Path:
    return tmp_path / "data"


@pytest.fixture
def archive(data_home: Path) -> Iterator[Archive]:
    with open_archive(
        GIT_COMMON_DIR,
        environment={"XDG_DATA_HOME": str(data_home)},
        home=Path("/nonexistent"),
        user_id=os.getuid(),
        created_by="0.1.0",
    ) as opened:
        yield opened


def lock_files(archive: Archive) -> list[str]:
    # The lock every open archive shares stays: the removal of the archive takes it alone.
    return sorted(
        entry.name
        for entry in (archive.folder / "locks").iterdir()
        if entry.name != IN_USE_LOCK
    )


def test_second_holder_waits_until_the_first_has_finished(archive: Archive) -> None:
    first_holds = threading.Event()
    first_may_finish = threading.Event()
    events: list[str] = []

    def hold_first() -> None:
        with archive.lock("state"):
            first_holds.set()
            first_may_finish.wait(WAIT)
            events.append("first finished")

    def hold_second() -> None:
        with archive.lock("state"):
            events.append("second started")

    first = threading.Thread(target=hold_first)
    second = threading.Thread(target=hold_second)
    first.start()
    assert first_holds.wait(WAIT)
    second.start()
    second.join(0.3)
    assert second.is_alive()

    first_may_finish.set()
    first.join(WAIT)
    second.join(WAIT)

    assert events == ["first finished", "second started"]


def test_work_under_the_same_lock_never_overlaps_and_leaves_no_file(
    tmp_path: Path, archive: Archive
) -> None:
    """Each round reads a count and writes it back one higher: an overlap loses a round."""
    counter = tmp_path / "counter"
    counter.write_text("0")
    workers, rounds = 8, 40

    def count() -> None:
        for _ in range(rounds):
            with archive.lock("state"):
                seen = int(counter.read_text())
                time.sleep(0)
                counter.write_text(str(seen + 1))

    threads = [threading.Thread(target=count) for _ in range(workers)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert int(counter.read_text()) == workers * rounds
    assert lock_files(archive) == []


def test_locks_with_different_names_do_not_wait_for_each_other(
    archive: Archive,
) -> None:
    """Two worktrees share an archive and index different states at the same time."""
    done = threading.Event()

    def hold_other() -> None:
        with archive.lock("other-state"):
            done.set()

    with archive.lock("state"):
        other = threading.Thread(target=hold_other, daemon=True)
        other.start()
        other.join(WAIT)

        assert done.is_set()


def test_lock_of_a_process_that_died_holding_it_is_free(
    data_home: Path, archive: Archive
) -> None:
    """A process can be killed while it indexes: no one must wait for it forever."""
    hold_and_die = (
        "import os, sys; from pathlib import Path; from factai.store import open_archive\n"
        "archive = open_archive(Path(sys.argv[1]), environment={'XDG_DATA_HOME': sys.argv[2]},"
        " home=Path('/nonexistent'), user_id=os.getuid(), created_by='0.1.0')\n"
        "held = archive.lock('state')\n"
        "held.__enter__()\n"
        "os._exit(0)\n"
    )
    subprocess.run(  # noqa: S603 - runs this interpreter with a fixed script
        [sys.executable, "-c", hold_and_die, str(GIT_COMMON_DIR), str(data_home)],
        check=True,
        timeout=30,
    )
    assert lock_files(archive) == ["state"]
    acquired = threading.Event()

    def hold() -> None:
        with archive.lock("state"):
            acquired.set()

    holder = threading.Thread(target=hold, daemon=True)
    holder.start()
    holder.join(WAIT)

    assert acquired.is_set()


def test_lock_on_a_file_that_its_last_holder_removed_is_taken_again(
    archive: Archive, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A holder removes the file when it has finished: who waited on it holds nothing."""
    system_lock = fcntl.flock
    waits = 0

    def lock_after_the_last_holder_removed_the_file(descriptor: int, how: int) -> None:
        nonlocal waits
        waits += 1
        if waits == 1:
            (archive.folder / "locks" / "state").unlink()
        system_lock(descriptor, how)

    monkeypatch.setattr(
        locks_module.fcntl, "flock", lock_after_the_last_holder_removed_the_file
    )

    with archive.lock("state"):
        other = os.open(archive.folder / "locks" / "state", os.O_RDWR)
        try:
            with pytest.raises(BlockingIOError):
                system_lock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
        finally:
            os.close(other)


@pytest.mark.parametrize(
    "name", ["", ".", "..", ".hidden", "a/b", "../VERSION", "a\0b", "a b", "x" * 129]
)
def test_lock_name_that_is_not_a_plain_file_name_is_refused(
    archive: Archive, name: str
) -> None:
    with pytest.raises(ValueError, match="name"), archive.lock(name):
        pass

    assert lock_files(archive) == []
    assert (archive.folder / "VERSION").read_bytes() == b"1\n0.1.0\n"


def test_creation_that_fails_as_if_the_file_were_being_removed_is_tried_again(
    archive: Archive, monkeypatch: pytest.MonkeyPatch
) -> None:
    """On macOS, creating a name another process is removing can fail as if it were missing."""
    real_open = os.open
    failed: list[str] = []

    def racing(
        path: str, flags: int, mode: int = 0o777, *, dir_fd: int | None = None
    ) -> int:
        if path == "state" and flags & os.O_CREAT and len(failed) < 3:
            failed.append(path)
            raise FileNotFoundError(2, "No such file or directory", path)
        return real_open(path, flags, mode, dir_fd=dir_fd)

    with monkeypatch.context() as patched:
        patched.setattr(os, "open", racing)
        with archive.lock("state"):
            held_files = lock_files(archive)

    assert failed == ["state"] * 3
    assert held_files == ["state"]
    assert lock_files(archive) == []


def test_lock_in_a_folder_that_is_gone_fails_instead_of_trying_for_ever(
    archive: Archive,
) -> None:
    """Every creation fails there: the error stands after a few tries."""
    os.unlink(archive.folder / "locks" / IN_USE_LOCK)
    os.rmdir(archive.folder / "locks")
    ended: list[BaseException] = []

    def take() -> None:
        try:
            with archive.lock("state"):
                pass
        except FileNotFoundError as error:
            ended.append(error)

    taking = threading.Thread(target=take, daemon=True)
    taking.start()
    taking.join(WAIT)

    assert not taking.is_alive()
    assert len(ended) == 1
