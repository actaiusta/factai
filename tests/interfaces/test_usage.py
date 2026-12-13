"""A command line factai does not take: code 1, and a message that repeats nothing written."""

from importlib import metadata
from typing import Any

import pytest
import typer.rich_utils

FILES = {"notes.md": "# Notes\n\nNothing yet.\n"}


@pytest.mark.parametrize(
    ("arguments", "named", "written"),
    [
        # A question left without quotes: the words after the first are extra.
        (
            ("status", "what", "secret-word"),
            "too many arguments",
            ("what", "secret-word"),
        ),
        (("stats",), "status", ("stats",)),
        ((), "status", ()),
        (("status", "--format", "xml-secret"), "console or json", ("xml-secret",)),
        (("status", "--model", "local:secret-model"), "--help", ("secret-model",)),
        (("status", "--secret-option"), "--help", ("secret-option",)),
        (("status", "-v", "--log"), "--log", ()),
    ],
)
def test_command_line_not_taken_ends_with_code_1_and_a_message_of_factai(
    indexing: Any,
    factai: Any,
    arguments: tuple[str, ...],
    named: str,
    written: tuple[str, ...],
) -> None:
    indexing(FILES)

    ran = factai(*arguments)

    assert ran.code == 1
    assert ran.out == ""
    assert ran.err.startswith("factai")
    assert named in ran.err
    assert len(ran.err.splitlines()) <= 2
    for text in written:
        assert text not in ran.err


def test_help_is_shown_with_code_0(factai: Any) -> None:
    ran = factai("status", "--help")

    assert ran.code == 0
    assert "--findings" in ran.out


def test_help_describes_factai_as_the_distribution_does(factai: Any) -> None:
    ran = factai("--help")

    assert metadata.metadata("factai")["Summary"] in ran.out


@pytest.mark.parametrize("forced", [True, None])
def test_help_has_colours_only_on_a_terminal_whatever_the_library_read_at_import(
    factai: Any, monkeypatch: pytest.MonkeyPatch, forced: bool | None
) -> None:
    """The library forces colours when GITHUB_ACTIONS, FORCE_COLOR or PY_COLORS is set.

    Measured with typer 0.29.1: it reads them once, when imported, from the process.
    """
    monkeypatch.setattr(typer.rich_utils, "FORCE_TERMINAL", forced)

    piped = factai("status", "--help")
    shown = factai("status", "--help", terminal=True)

    assert "\x1b" not in piped.out
    assert "--findings" in piped.out
    assert "\x1b[" in shown.out
    # What the library had read is left as it was.
    assert typer.rich_utils.FORCE_TERMINAL is forced
