"""How a command ends when its reader goes, when the user stops it, when the archive is damaged."""

import io
import logging
from typing import Any

import pytest

from factai import knowledge

FILES = {"notes.md": "# Notes\n\nNothing yet.\n"}


class ClosedPipe(io.StringIO):
    """Standard output read by a program that stopped reading, as `head` does."""

    def write(self, text: str) -> int:
        raise BrokenPipeError


def test_reader_that_stops_reading_leaves_the_code_of_the_command(
    indexing: Any, factai: Any
) -> None:
    indexing(FILES)

    ran = factai("status", out=ClosedPipe())

    assert ran.code == 0
    assert ran.err == ""


def test_command_stopped_by_the_user_ends_with_130_and_leaves_logging_as_it_was(
    indexing: Any, factai: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    indexing(FILES)
    logger = logging.getLogger("factai")
    kept = (logger.handlers[:], logger.propagate, logging.getLogger().handlers[:])

    def stopped(*arguments: object) -> object:
        raise KeyboardInterrupt

    monkeypatch.setattr(knowledge, "known_findings", stopped)

    ran = factai("status", "-vv")

    assert ran.code == 130
    assert ran.err.splitlines()[-1] == "factai: interrupted."
    assert (logger.handlers, logger.propagate, logging.getLogger().handlers) == kept


@pytest.mark.parametrize(
    ("version", "said"),
    [
        (
            "not a version\n",
            [
                (
                    "factai: the archive in {folder} is damaged"
                    " or belongs to another repository."
                ),
                "Move that folder elsewhere: the next command makes a new archive.",
            ],
        ),
        (
            "99\n9.9.9\n",
            [
                (
                    "factai: the archive in {folder} was written by a later factai,"
                    " from version 9.9.9."
                ),
                (
                    "Update factai, or move that folder elsewhere:"
                    " the next command makes a new archive."
                ),
            ],
        ),
    ],
)
def test_archive_this_factai_cannot_read_is_named_with_the_folder_to_move_aside(
    indexing: Any, factai: Any, version: str, said: list[str]
) -> None:
    """Moved aside, not removed: a later factai, or a repair, may still read it."""
    corpus = indexing(FILES)
    (corpus.archive.folder / "VERSION").write_text(version)

    ran = factai("status")

    assert ran.code == 1
    assert ran.out == ""
    assert ran.err.splitlines() == [
        line.format(folder=corpus.archive.folder) for line in said
    ]


def test_damaged_text_leads_to_a_command_that_removes_the_archive(
    checkout: Any, factai: Any
) -> None:
    """factai status reads the texts of the observations of the state: no way out."""
    checkout.write("notes.md", FILES["notes.md"])
    checkout.commit()
    asked = factai(
        "ask",
        "What do the notes say?",
        "--from",
        "notes.md",
        environment=factai.model_environment,
        replies=[
            factai.answer(
                {"statement": "Nothing yet.", "citations": [{"quote": "Nothing yet."}]}
            )
        ],
    )
    (archive,) = (checkout.data / "factai" / "corpora").iterdir()
    for kept in (archive / "blobs").rglob("*/*"):
        kept.unlink()

    stopped = factai("status")
    removed = factai("rm", "--yes")
    after = factai("status")

    assert asked.code == 0
    assert (stopped.code, stopped.err.splitlines()) == (
        1,
        [
            "factai: a text kept in the archive of this repository is damaged.",
            "Remove the archive with factai rm: the next command makes a new one.",
        ],
    )
    assert (removed.code, after.code) == (0, 0)
