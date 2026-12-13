"""`factai rm`: the archive of the repository, and the archives of repositories that are gone."""

import io
import json
import os
from pathlib import Path
from typing import Any

import pytest

from factai.store import removal

FILES = {"src/app.py": "def run():\n    return 1\n"}
CLAIM = {"statement": "run is defined.", "citations": [{"quote": "def run():"}]}


class Typed(io.StringIO):
    """What a person types at a terminal."""

    def isatty(self) -> bool:
        return True


def observed(checkout: Any, factai: Any) -> Path:
    """Commit the files, make one observation, and return the folder of the archive."""
    for path, content in FILES.items():
        checkout.write(path, content)
    checkout.commit()
    asked = factai(
        "ask",
        "What is run?",
        "--from",
        "run",
        environment=factai.model_environment,
        replies=[factai.answer(CLAIM)],
    )
    assert asked.code == 0
    (folder,) = (checkout.data / "factai" / "corpora").iterdir()
    return folder


def shown(folder: Path, home: Path) -> str:
    return (
        "~/" + str(folder.relative_to(home))
        if folder.is_relative_to(home)
        else str(folder)
    )


def test_without_an_archive_nothing_is_removed_and_none_is_made(
    checkout: Any, factai: Any
) -> None:
    checkout.write("notes.md", "# Notes\n")
    checkout.commit()

    ran = factai("rm", "--yes")

    assert (ran.code, ran.out, ran.err) == (0, "No archive for this repository.\n", "")
    assert not (checkout.data / "factai" / "corpora").exists()


def test_archive_is_shown_then_removed_and_the_next_command_starts_again(
    checkout: Any, factai: Any
) -> None:
    folder = observed(checkout, factai)

    ran = factai("rm", "--yes")

    assert ran.code == 0
    lines = ran.out.splitlines()
    assert lines[0] == f"Archive    {folder}"
    assert lines[1].startswith("Holds      1 observation · 1 finding · ")
    assert lines[1].endswith(" KB")
    assert lines[2] == f"Removed {folder}"
    assert not folder.exists()
    assert "First run in this repository" in factai("status").err


@pytest.mark.parametrize(
    ("typed", "removed"),
    [("y\n", True), ("YES\n", True), ("n\n", False), ("\n", False)],
)
def test_a_person_confirms_at_the_terminal(
    checkout: Any, factai: Any, typed: str, removed: bool
) -> None:
    folder = observed(checkout, factai)

    ran = factai("rm", stdin=Typed(typed))

    assert ran.code == 0
    assert (
        "Remove it? Its observations, findings and kept texts cannot be recovered. [y/N] "
        in ran.err
    )
    assert folder.exists() is not removed
    assert ran.out.splitlines()[-1] == (
        f"Removed {folder}" if removed else "Nothing removed."
    )


@pytest.mark.parametrize("arguments", [("rm",), ("rm", "--format", "json")])
def test_without_yes_and_without_a_terminal_to_ask_in_nothing_is_removed(
    checkout: Any, factai: Any, arguments: tuple[str, ...]
) -> None:
    folder = observed(checkout, factai)

    ran = factai(*arguments, stdin=io.StringIO("y\n"))

    assert ran.code == 1
    assert ran.out == ""
    assert ran.err == (
        "factai: rm removes for good, and asks first.\n"
        "Add --yes to remove without asking.\n"
    )
    assert folder.exists()


def test_json_says_what_was_removed_and_has_no_state(
    checkout: Any, factai: Any
) -> None:
    folder = observed(checkout, factai)

    envelope = json.loads(factai("rm", "--yes", "--format", "json").out)

    assert envelope["command"] == "rm"
    assert envelope["state"] is None
    (archive,) = envelope["data"]["archives"]
    assert archive["folder"] == str(folder)
    assert archive["repository"] == os.path.realpath(checkout.root / ".git")
    assert (archive["observations"], archive["findings"]) == (1, 1)
    assert archive["bytes"] > 0


def test_an_archive_in_use_by_another_command_is_not_removed(
    checkout: Any, factai: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = observed(checkout, factai)
    monkeypatch.setattr(removal, "IN_USE_WAIT_SECONDS", 0.2)

    with checkout.archive():
        ran = factai("rm", "--yes")

    assert ran.code == 1
    assert ran.err == (
        "factai: another factai command is using the archive.\n"
        "Run factai rm again when it ends.\n"
    )
    assert folder.exists()


def test_an_archive_that_is_a_symbolic_link_is_not_followed(
    checkout: Any, factai: Any, tmp_path: Path
) -> None:
    folder = observed(checkout, factai)
    elsewhere = tmp_path / "elsewhere"
    folder.rename(elsewhere)
    folder.symlink_to(elsewhere)

    ran = factai("rm", "--yes")

    assert ran.code == 1
    assert "is a symbolic link" in ran.err
    assert (elsewhere / "factai.db").exists()


def other_repository(checkout: Any, factai: Any, name: str) -> Path:
    """A second repository with an archive in the same data folder; return its root."""
    root = checkout.root.parent / name
    root.mkdir()
    checkout.git("init", "-q", "-b", "main", folder=root)
    (root / "a.md").write_text("# A\n")
    checkout.git("add", "-A", folder=root)
    checkout.git("commit", "-q", "-m", "a commit", folder=root)
    assert factai("status", "-C", str(root)).code == 0
    return root


def test_gone_removes_only_the_archives_of_repositories_no_longer_at_their_path(
    checkout: Any, factai: Any, tmp_path: Path
) -> None:
    here = observed(checkout, factai)
    moved = other_repository(checkout, factai, "moved")
    corpora = checkout.data / "factai" / "corpora"
    gone = next(one for one in corpora.iterdir() if one != here)
    moved.rename(tmp_path / "renamed")

    ran = factai("rm", "--gone", "--yes")

    assert ran.code == 0
    assert ran.out.splitlines() == [
        "Archives whose repository is no longer at its recorded path:",
        f"  {gone}  {os.path.realpath(moved / '.git')}  0 observations",
        "Removed 1 archive.",
    ]
    assert here.exists()
    assert not gone.exists()


def test_gone_works_outside_a_repository_and_says_when_none_is_gone(
    checkout: Any, factai: Any, tmp_path: Path
) -> None:
    observed(checkout, factai)
    outside = tmp_path / "outside"
    outside.mkdir()

    ran = factai("rm", "--gone", "--yes", folder=outside)

    assert (ran.code, ran.out) == (0, "No archive whose repository is gone.\n")


def test_gone_does_not_follow_an_archive_that_is_a_symbolic_link(
    checkout: Any, factai: Any, tmp_path: Path
) -> None:
    here = observed(checkout, factai)
    moved = other_repository(checkout, factai, "moved")
    corpora = checkout.data / "factai" / "corpora"
    linked = next(one for one in corpora.iterdir() if one != here)
    elsewhere = tmp_path / "kept-elsewhere"
    linked.rename(elsewhere)
    linked.symlink_to(elsewhere)
    moved.rename(tmp_path / "renamed")

    ran = factai("rm", "--gone", "--yes")

    assert (ran.code, ran.out) == (0, "No archive whose repository is gone.\n")
    assert (elsewhere / "factai.db").exists()
    assert here.exists()


def test_json_without_an_archive_lists_none_and_makes_none(
    checkout: Any, factai: Any
) -> None:
    checkout.write("notes.md", "# Notes\n")
    checkout.commit()

    envelope = json.loads(factai("rm", "--yes", "--format", "json").out)

    assert (envelope["state"], envelope["data"]) == (None, {"archives": []})
    assert not (checkout.data / "factai" / "corpora").exists()


@pytest.mark.parametrize("arguments", [("rm", "--yes"), ("rm", "--gone", "--yes")])
def test_a_data_folder_whose_corpora_is_a_symbolic_link_stops_the_removal(
    checkout: Any, factai: Any, tmp_path: Path, arguments: tuple[str, ...]
) -> None:
    folder = observed(checkout, factai)
    corpora = folder.parent
    elsewhere = tmp_path / "corpora-elsewhere"
    corpora.rename(elsewhere)
    corpora.symlink_to(elsewhere)

    ran = factai(*arguments)

    assert ran.code == 1
    assert "is a symbolic link" in ran.err
    assert (elsewhere / folder.name / "factai.db").exists()
