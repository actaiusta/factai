"""The `factai` program that installing the package gives, run as a user runs it."""

import subprocess
import sys
from importlib import metadata
from pathlib import Path
from typing import Any

import pytest


def installed_program(name: str) -> Path:
    (entry,) = metadata.entry_points(group="console_scripts", name=name)
    program = Path(sys.executable).parent / name
    if not program.is_file():
        pytest.skip(f"{entry.value} is declared but not installed next to Python")
    return program


def test_installed_factai_indexes_with_its_own_processes_and_writes_nothing_there(
    checkout: Any, tmp_path: Path
) -> None:
    """The documents are analysed in processes that start from the program again: one
    that ran the command again in each would wait on the state it is indexing.
    """
    for number in range(4):
        checkout.write(f"docs/note-{number}.md", f"# Note {number}\n\nText.\n")
    checkout.commit()

    done = subprocess.run(  # noqa: S603 - the program this package installs
        [installed_program("factai"), "status", "-C", str(checkout.root)],
        env={**checkout.environment, "XDG_DATA_HOME": str(checkout.data)},
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )

    assert done.returncode == 0, done.stderr
    assert "Documents  4 · markdown 4" in done.stdout
    assert done.stderr.startswith("First run in this repository")
    # Nothing is written in the repository analysed.
    assert checkout.git("status", "--porcelain", "--ignored") == b""


def test_the_entry_point_of_the_installed_program_loads_no_command() -> None:
    """The program imports its entry point before anything else, and so does each process
    that analyses documents, which starts from the program again: the commands load later.
    """
    first = "from factai.interfaces.cli import main; import sys; print(*sorted(sys.modules))"

    done = subprocess.run(  # noqa: S603 - this interpreter with a fixed statement
        [sys.executable, "-I", "-c", first],
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )

    loaded = {name for name in done.stdout.split() if name.split(".")[0] == "factai"}
    assert loaded == {"factai", "factai.interfaces", "factai.interfaces.cli"}
