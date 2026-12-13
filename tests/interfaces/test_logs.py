"""The log: what libraries record stays out, and an unexpected condition has a stable name."""

import logging
import re
from pathlib import Path
from typing import Any

import pytest

from factai import knowledge

FILES = {"notes.md": "# Notes\n\nNothing yet.\n"}
PROMPT = "PROMPT-TEXT-OF-THE-REQUEST"


def test_libraries_that_configure_logging_write_nothing(
    indexing: Any, factai: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A provider library with its own variable set configures logging when imported,
    and then records the options of each request: the prompt among them.
    """
    indexing(FILES)
    log = tmp_path / "factai.log"
    known_findings = knowledge.known_findings
    # As in a program of its own: the test runner keeps handlers at the root.
    monkeypatch.setattr(logging.getLogger(), "handlers", [])

    def as_a_provider_library(*arguments: Any) -> Any:
        logging.basicConfig()
        for name in ("anthropic", "openai", "google_genai", "httpx2"):
            logging.getLogger(name).setLevel(logging.DEBUG)
            logging.getLogger(f"{name}._base_client").debug(
                "Request options: %s", PROMPT
            )
            logging.getLogger(f"{name}._base_client").warning("Retrying: %s", PROMPT)
        return known_findings(*arguments)

    monkeypatch.setattr(knowledge, "known_findings", as_a_provider_library)

    ran = factai("status", "-vv", "--log", str(log))

    assert ran.code == 0
    assert PROMPT not in ran.err + ran.out + log.read_text()


def failure_name(err: str) -> str:
    found = re.search(r"internal error ([0-9a-f]{8})", err)
    assert found is not None, err
    return found.group(1)


def test_same_unexpected_condition_has_the_same_name_and_another_has_another(
    indexing: Any, factai: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    indexing(FILES)

    told = iter(range(3))

    def failing(*arguments: object, **keywords: object) -> object:
        # Another message each time: the name comes from the kind and the place.
        raise KeyError(f"key {next(told)}")

    def failing_otherwise(*arguments: object) -> object:
        raise LookupError("x")

    monkeypatch.setattr(knowledge, "known_findings", failing)
    first, again = factai("status"), factai("status")
    # The same kind at another place of factai, and another kind at the same place.
    monkeypatch.undo()
    monkeypatch.setattr(knowledge, "pending_claims", failing)
    elsewhere = factai("status")
    monkeypatch.setattr(knowledge, "known_findings", failing_otherwise)
    other = factai("status")

    assert first.code == again.code == elsewhere.code == other.code == 1
    assert failure_name(first.err) == failure_name(again.err)
    assert failure_name(first.err) != failure_name(elsewhere.err)
    assert failure_name(first.err) != failure_name(other.err)
    assert "KeyError" in elsewhere.err
    # Without -v the detail is still written, as a warning is.
    assert "KeyError" in first.err
    assert "factai/interfaces/operations/status.py" in first.err
