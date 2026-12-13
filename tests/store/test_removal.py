"""Tests of removing archives: whole or not at all, never under a command that uses them."""

import errno
import os
import shutil
import threading
import time
from pathlib import Path
from typing import Any

import pytest

from factai.store import (
    archive_to_remove,
    archives_gone,
    archives_left_behind,
    locks,
    open_archive,
    removal,
    remove_archives,
)
from factai.store.folders import open_corpora_folder
from factai.store.location import archive_id

GIT_COMMON_DIR = Path("/home/anna/project/.git")
WAIT = 5.0


def where(data_home: Path) -> dict[str, Any]:
    return {
        "environment": {"XDG_DATA_HOME": str(data_home)},
        "home": Path("/nonexistent"),
        "user_id": os.getuid(),
    }


def make_archive(data_home: Path, git_common_dir: Path = GIT_COMMON_DIR) -> Path:
    open_archive(git_common_dir, created_by="0.1.0", **where(data_home)).close()
    return data_home / "factai" / "corpora" / archive_id(git_common_dir)


def corpora_names(data_home: Path) -> list[str]:
    return sorted(entry.name for entry in (data_home / "factai" / "corpora").iterdir())


def test_without_a_data_folder_there_is_nothing_to_remove_and_nothing_is_made(
    tmp_path: Path,
) -> None:
    data_home = tmp_path / "data"

    assert archive_to_remove(GIT_COMMON_DIR, **where(data_home)) is None
    assert archives_gone(**where(data_home)) == ()
    assert not data_home.exists()


def test_removal_waits_for_the_command_that_uses_the_archive(tmp_path: Path) -> None:
    data_home = tmp_path / "data"
    folder = make_archive(data_home)
    summary = archive_to_remove(GIT_COMMON_DIR, **where(data_home))
    assert summary is not None
    opened = threading.Event()
    left_at: list[float] = []

    def use() -> None:
        with open_archive(GIT_COMMON_DIR, created_by="0.1.0", **where(data_home)):
            opened.set()
            time.sleep(0.3)
            left_at.append(time.monotonic())

    user = threading.Thread(target=use)
    user.start()
    assert opened.wait(WAIT)
    remove_archives((summary,), **where(data_home))
    removed_at = time.monotonic()
    user.join(WAIT)

    assert left_at and removed_at >= left_at[0]
    assert not folder.exists()
    assert corpora_names(data_home) == []


def test_a_command_waiting_while_the_archive_is_removed_opens_a_new_one(
    tmp_path: Path,
) -> None:
    data_home = tmp_path / "data"
    folder = make_archive(data_home)
    created: list[bool] = []

    def open_it() -> None:
        with open_archive(
            GIT_COMMON_DIR, created_by="0.1.0", **where(data_home)
        ) as archive:
            created.append(archive.created)

    with (
        open_corpora_folder(**where(data_home)) as corpora,
        corpora.subfolder(folder.name) as archive_folder,
        archive_folder.subfolder("locks") as locks_folder,
        locks.alone(locks_folder, "in-use", WAIT),
    ):
        opener = threading.Thread(target=open_it)
        opener.start()
        time.sleep(0.2)
        assert opener.is_alive()
        shutil.rmtree(folder)
    opener.join(WAIT)

    assert created == [True]
    assert (folder / "factai.db").exists()


def test_an_interrupted_removal_is_finished_by_the_next_and_is_never_an_archive(
    tmp_path: Path,
) -> None:
    data_home = tmp_path / "data"
    gone = make_archive(data_home, tmp_path / "moved" / ".git")
    halfway = gone.with_name(".removing-" + gone.name)
    gone.rename(halfway)

    assert archives_left_behind(with_empty=True, **where(data_home)) == ()
    assert archives_gone(**where(data_home)) == ()

    make_archive(data_home)
    summary = archive_to_remove(GIT_COMMON_DIR, **where(data_home))
    assert summary is not None
    remove_archives((summary,), **where(data_home))

    assert corpora_names(data_home) == []


def test_a_removal_that_finds_a_file_added_meanwhile_is_tried_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data_home = tmp_path / "data"
    folder = make_archive(data_home)
    summary = archive_to_remove(GIT_COMMON_DIR, **where(data_home))
    assert summary is not None
    remove_tree = shutil.rmtree
    calls: list[str] = []

    def not_empty_once(name: str, **arguments: Any) -> None:
        calls.append(name)
        if len(calls) == 1:
            raise OSError(errno.ENOTEMPTY, "Directory not empty")
        remove_tree(name, **arguments)

    monkeypatch.setattr(removal.shutil, "rmtree", not_empty_once)
    remove_archives((summary,), **where(data_home))

    assert calls == [".removing-" + folder.name] * 2
    assert corpora_names(data_home) == []


def test_an_archive_whose_database_cannot_be_read_is_described_by_its_size(
    tmp_path: Path,
) -> None:
    data_home = tmp_path / "data"
    folder = make_archive(data_home)
    (folder / "factai.db").write_bytes(b"not a database" * 100)

    summary = archive_to_remove(GIT_COMMON_DIR, **where(data_home))

    assert summary is not None
    assert (summary.observations, summary.findings) == (None, None)
    assert summary.repository == GIT_COMMON_DIR
    assert summary.bytes >= 1400


def test_gone_lists_the_archives_without_observations_too(tmp_path: Path) -> None:
    data_home = tmp_path / "data"
    here = tmp_path / "here" / ".git"
    here.mkdir(parents=True)
    make_archive(data_home, here)
    gone = make_archive(data_home, tmp_path / "moved" / ".git")

    found = archives_gone(**where(data_home))

    assert [(one.folder, one.observations, one.findings) for one in found] == [
        (gone, 0, 0)
    ]
