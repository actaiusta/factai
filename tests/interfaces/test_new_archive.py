"""The notes on a new archive: the first run, and the archives a moved repository left behind."""

import os
from pathlib import Path
from typing import Any

FILES = {"src/app.py": "def run():\n    return 1\n"}
CLAIM = {"statement": "run is defined.", "citations": [{"quote": "def run():"}]}
NOTICE = (
    "factai: new archive for this repository."
    " Archives whose repository is no longer at its recorded path:\n"
)
CLOSING = (
    "Their findings stay there and come back if the repository returns to that path;"
    " factai rm --gone forgets them.\n"
)


def observed_repository(checkout: Any, factai: Any) -> Path:
    """Commit the files, make one observation, and return the git folder as git resolves it."""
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
    return Path(os.path.realpath(checkout.root / ".git"))


def move(checkout: Any, name: str) -> None:
    moved = checkout.root.parent / name
    checkout.root.rename(moved)
    checkout.root = moved


def archive_folder(checkout: Any) -> Path:
    (folder,) = (checkout.data / "factai" / "corpora").iterdir()
    return folder


def test_moved_repository_is_told_where_its_findings_stayed_once(
    checkout: Any, factai: Any
) -> None:
    old_git = observed_repository(checkout, factai)
    old_archive = archive_folder(checkout)
    move(checkout, "renamed")

    first, second = factai("status"), factai("status")

    assert first.code == second.code == 0
    listed = f"  {old_archive}  {old_git}  1 observation, last 2026-11-14 09:30 UTC\n"
    assert first.err.startswith(NOTICE + listed + CLOSING + "First run in this ")
    assert second.err == ""
    assert first.out == second.out


def test_notes_on_a_new_archive_come_even_when_the_command_then_fails(
    checkout: Any, factai: Any
) -> None:
    observed_repository(checkout, factai)
    move(checkout, "renamed")

    ran = factai("show", "nowhere")

    assert ran.code == 1
    notes, usage = ran.err.split("First run in this repository: 1 document indexed;")
    assert notes.startswith(NOTICE)
    assert "\nfactai: no unit of the state has a key that ends so.\n" in usage
    assert factai("status").err == ""


def test_first_run_line_is_written_even_when_the_first_command_fails(
    checkout: Any, factai: Any
) -> None:
    for path, content in FILES.items():
        checkout.write(path, content)
    checkout.commit()

    ran = factai("show", "nowhere")

    assert ran.code == 1
    assert ran.err.startswith("First run in this repository: 1 document indexed;")
    assert factai("status").err == ""


def test_path_with_a_line_break_stays_on_its_line(
    new_checkout: Any, factai: Any
) -> None:
    checkout = new_checkout(name="old\nname")
    factai = type(factai)(checkout)
    observed_repository(checkout, factai)
    move(checkout, "renamed")

    ran = factai("status")

    notice, listed, closing, *_ = ran.err.split("\n")
    assert notice + "\n" == NOTICE
    assert listed.startswith("  ")
    assert "old\\x0aname/.git  1 observation" in listed
    assert closing + "\n" == CLOSING


def test_clone_elsewhere_leaves_nothing_behind(
    checkout: Any, factai: Any, tmp_path: Path
) -> None:
    observed_repository(checkout, factai)
    clone = tmp_path / "clone"
    checkout.git("clone", "-q", str(checkout.root), str(clone))

    ran = factai("status", folder=clone)

    assert ran.code == 0
    assert ran.err.startswith("First run in this repository: 1 document indexed;")
    assert "no longer at its recorded path" not in ran.err
