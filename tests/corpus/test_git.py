"""Tests that reading a repository runs nothing the repository names."""

import os
import stat
from pathlib import Path
from typing import Any

import pytest

from factai.corpus import Git, GitFailed, GitNotFound

PROGRAM = "def run():\n    return 1\n"


def planted_program(folder: Path, name: str, marker: Path) -> Path:
    """Write a program that leaves a mark when it runs, and passes its input on."""
    program = folder / name
    program.write_text(f'#!/bin/sh\necho ran >> "{marker}"\ncat\n')
    program.chmod(program.stat().st_mode | stat.S_IXUSR)
    return program


def test_reading_a_repository_runs_none_of_the_programs_it_names(
    checkout: Any, tmp_path: Path
) -> None:
    """A monitor, a filter, a converter and hooks: git would run them on a plain `status`."""
    marker = tmp_path / "ran"
    planted = tmp_path / "planted"
    planted.mkdir()
    checkout.write("app.py", PROGRAM)
    checkout.write(".gitattributes", "* filter=planted diff=planted\n")
    checkout.commit()
    monitor = planted_program(planted, "monitor", marker)
    for key, name in (
        ("core.fsmonitor", "monitor"),
        ("filter.planted.clean", "clean"),
        ("filter.planted.smudge", "smudge"),
        ("filter.planted.process", "process"),
        ("diff.planted.textconv", "textconv"),
    ):
        checkout.git("config", key, str(planted_program(planted, name, marker)))
    hooks = checkout.root / ".git" / "hooks"
    for hook in (
        "post-index-change",
        "pre-commit",
        "post-checkout",
        "reference-transaction",
    ):
        planted_program(hooks, hook, marker)
    marker.unlink(missing_ok=True)
    checkout.write("app.py", PROGRAM + "\n# changed\n")
    checkout.write("new.py", "x = 1\n")

    state = checkout.index()

    assert state.uncommitted is not None
    assert not marker.exists()
    assert monitor.exists()


def test_git_variables_of_the_environment_do_not_reach_git(
    checkout: Any, new_checkout: Any, tmp_path: Path
) -> None:
    """A variable can move the repository, its index or its configuration elsewhere."""
    marker = tmp_path / "ran"
    monitor = planted_program(tmp_path, "monitor", marker)
    elsewhere = new_checkout()
    elsewhere.write("other.py", "y = 2\n")
    elsewhere.commit()
    checkout.write("app.py", PROGRAM)
    revision = checkout.commit()
    inherited = {
        **checkout.environment,
        "GIT_DIR": str(elsewhere.root / ".git"),
        "GIT_WORK_TREE": str(elsewhere.root),
        "GIT_INDEX_FILE": str(tmp_path / "another-index"),
        "GIT_CONFIG_COUNT": "1",
        "GIT_CONFIG_KEY_0": "core.fsmonitor",
        "GIT_CONFIG_VALUE_0": str(monitor),
        "GIT_CONFIG_GLOBAL": str(tmp_path / "missing"),
    }
    git = Git(inherited)

    said = git.run(checkout.root, "rev-parse", "HEAD")
    listed = git.run(checkout.root, "ls-files", "-s", "-z")

    assert said.decode().strip() == revision
    assert b"app.py" in listed and b"other.py" not in listed
    assert not marker.exists()


def test_git_never_waits_for_someone_to_type(checkout: Any) -> None:
    """Asked for its variables, git shows the one that forbids prompts and no input."""
    checkout.git("config", "alias.environment", "!env")

    said = Git(checkout.environment).run(checkout.root, "environment").decode()

    assert "GIT_TERMINAL_PROMPT=0" in said.splitlines()


def test_failed_command_says_which_one_and_nothing_git_wrote(checkout: Any) -> None:
    with pytest.raises(GitFailed) as failed:
        Git(checkout.environment).run(checkout.root, "rev-parse", "no-such-MARKER")

    assert failed.value.arguments == ("rev-parse", "no-such-MARKER")
    assert failed.value.status != 0
    assert "fatal" not in str(failed.value)


def test_machine_without_git_is_told_apart_from_a_failed_command(
    checkout: Any, tmp_path: Path
) -> None:
    empty = tmp_path / "no-programs"
    empty.mkdir()

    with pytest.raises(GitNotFound):
        Git({"PATH": str(empty), "HOME": os.fspath(tmp_path)}).run(
            checkout.root, "version"
        )
