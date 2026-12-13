"""The file of --log: a link in the repository must not make factai write elsewhere."""

import os
import stat
import threading
from pathlib import Path
from typing import Any

import pytest

FILES = {"notes.md": "# Notes\n\nNothing yet.\n"}
LINES_OF_THE_USER = "export PATH=$HOME/bin:$PATH\n"


@pytest.fixture
def file_of_the_user(tmp_path: Path) -> Path:
    target = tmp_path / "bashrc"
    target.write_text(LINES_OF_THE_USER)
    return target


def symbolic_link(root: Path, target: Path) -> None:
    (root / "factai.log").symlink_to(target)


def hard_link(root: Path, target: Path) -> None:
    os.link(target, root / "factai.log")


def folder(root: Path, target: Path) -> None:
    (root / "factai.log").mkdir()


@pytest.mark.parametrize(
    ("planted", "said"),
    [
        (symbolic_link, "symbolic link"),
        (hard_link, "more than one name"),
        (folder, "not a regular file"),
    ],
)
def test_log_through_a_link_or_onto_a_folder_stops_with_a_usage_error(
    indexing: Any, factai: Any, file_of_the_user: Path, planted: Any, said: str
) -> None:
    corpus = indexing(FILES)
    planted(corpus.checkout.root, file_of_the_user)

    ran = factai("status", "--log", "factai.log", "-vv")

    assert ran.code == 1
    assert said in ran.err
    assert ran.out == ""
    assert file_of_the_user.read_text() == LINES_OF_THE_USER


def test_log_onto_a_named_pipe_stops_without_waiting_for_a_reader(
    indexing: Any, factai: Any
) -> None:
    pipe = indexing(FILES).checkout.root / "factai.log"
    os.mkfifo(pipe)
    done: list[Any] = []

    command = threading.Thread(
        target=lambda: done.append(factai("status", "--log", "factai.log"))
    )
    command.start()
    command.join(timeout=20)
    waited = command.is_alive()
    if waited:
        # Let the waiting command go before failing.
        with open(pipe, "rb"):
            command.join()

    assert not waited
    assert done[0].code == 1
    assert "not a regular file" in done[0].err


def test_new_log_file_is_for_the_user_alone_and_holds_the_record(
    indexing: Any, factai: Any, tmp_path: Path
) -> None:
    indexing(FILES)
    log = tmp_path / "logs" / "factai.log"
    log.parent.mkdir()

    ran = factai("status", "--log", str(log))

    assert ran.code == 0
    assert stat.S_IMODE(log.stat().st_mode) == 0o600
    assert "indexed state" in log.read_text()


def test_existing_log_file_of_the_user_is_added_to(
    indexing: Any, factai: Any, tmp_path: Path
) -> None:
    indexing(FILES)
    log = tmp_path / "factai.log"
    log.write_text("earlier line\n")

    assert factai("status", "--log", str(log)).code == 0
    assert factai("status", "--log", str(log)).code == 0

    lines = log.read_text().splitlines()
    assert lines[0] == "earlier line"
    assert sum("indexed state" in line for line in lines) == 2
