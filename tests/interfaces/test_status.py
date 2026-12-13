"""`factai status`: the state, the documents and the knowledge, in the console and in JSON."""

import json
from pathlib import Path
from typing import Any

FILES = {
    "src/app.py": "def run():\n    return 1\n",
    "notes.md": "# Notes\n\nNothing.\n",
}


def test_first_command_in_a_repository_says_so_once_on_standard_error(
    checkout: Any, factai: Any
) -> None:
    for path, content in FILES.items():
        checkout.write(path, content)
    checkout.commit()

    first, second = factai("status"), factai("status")

    assert first.code == second.code == 0
    assert first.err.startswith("First run in this repository: 2 documents indexed;")
    assert second.err == ""
    assert first.out == second.out
    assert first.out.startswith("State      ")


def test_json_is_the_only_thing_on_standard_output(checkout: Any, factai: Any) -> None:
    for path, content in FILES.items():
        checkout.write(path, content)
    revision = checkout.commit()

    ran = factai("status", "--format", "json")

    assert ran.code == 0
    envelope = json.loads(ran.out)
    assert envelope["schema"] == "factai/1"
    assert envelope["command"] == "status"
    assert envelope["state"]["revision"] == revision
    assert envelope["status"] == {"code": "complete", "cause": None}
    assert envelope["data"]["documents"]["total"] == 2
    assert ran.err.startswith("First run")


def test_folder_named_with_c_is_taken_from_where_the_command_runs(
    indexing: Any, factai: Any, tmp_path: Path
) -> None:
    corpus = indexing(FILES)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    relative = Path("..") / corpus.checkout.root.name

    ran = factai("status", "-C", str(relative), folder=elsewhere)

    assert ran.code == 0
    assert ran.out.startswith(f"State      {corpus.state.revision[:12]}")


def test_folder_outside_a_repository_is_a_usage_error_without_json(
    factai: Any, tmp_path: Path
) -> None:
    ran = factai("status", "--format", "json", folder=tmp_path)

    assert ran.code == 1
    assert ran.out == ""
    assert "not inside a git repository" in ran.err
    assert len(ran.err.splitlines()) <= 2


def test_repository_without_a_commit_is_named_with_the_action(
    checkout: Any, factai: Any
) -> None:
    checkout.write("notes.md", "# Notes\n")

    ran = factai("status")

    assert ran.code == 1
    assert "no commit" in ran.err
    assert "commit" in ran.err.splitlines()[-1]


def test_status_twice_writes_the_same_bytes(indexing: Any, factai: Any) -> None:
    corpus = indexing(FILES)
    corpus.checkout.write("notes.md", "# Notes\n\nSomething.\n")

    for output in ("console", "json"):
        first = factai("status", "--format", output)
        second = factai("status", "--format", output)
        assert first.code == second.code == 0
        assert first.out == second.out
