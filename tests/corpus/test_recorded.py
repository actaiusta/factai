"""Tests of a state as the archive records it: given back as it was read, from the archive alone."""

import os
from typing import Any

import pytest

from factai.corpus import Limits, StateReader, StateUnreadable, recorded_state

APP = "class Session:\n    def send(self, request):\n        return request\n"
TOKEN = "ghp_" + "a1B2c3D4e5F6g7H8i9J0" + "k1L2m3N4o5P6q7R8"


def every_kind_of_file(checkout: Any) -> None:
    """Documents read, excluded and not readable, a file that is no document, changes."""
    checkout.write("src/app.py", APP)
    checkout.write("README.md", "# Project\n\nIntro.\n")
    checkout.write("settings.py", f'API_KEY = "{TOKEN}"\n')
    checkout.write("old.txt", "Gone soon.\n")
    checkout.commit()
    checkout.write("uv.lock", "name = locked\n")
    checkout.write("large.txt", "word " * 400_000)
    checkout.write("notes.md", "# Notes\n\nAdded, not committed.\n")
    os.remove(os.path.join(checkout.root, "old.txt"))
    os.symlink("/etc/hosts", os.path.join(checkout.root, "outside"))


def read_back(checkout: Any, state: Any) -> list[tuple[str, object, object]]:
    """Every unit of every document, with its text, as a reader of the state gives them."""
    with checkout.archive() as archive:
        reader = StateReader(state, archive)
        return [
            (unit.key, unit, reader.text(unit).text if unit.has_text else None)
            for document in state.documents
            for unit in reader.units(document.path)
        ]


def test_state_comes_back_from_the_archive_as_it_was_read(checkout: Any) -> None:
    every_kind_of_file(checkout)
    state = checkout.index(limits=Limits(detection_s=0.01))

    with checkout.archive() as archive:
        recorded = recorded_state(archive, state.id)

    assert recorded == state
    assert {document.path for document in state.documents} >= {"uv.lock", "large.txt"}
    assert state.non_documents and state.deleted
    assert read_back(checkout, recorded) == read_back(checkout, state)


def test_state_of_another_moment_comes_back_whatever_the_folder_holds_now(
    checkout: Any,
) -> None:
    """Nothing of the working folder is read: the files of that moment may be gone."""
    every_kind_of_file(checkout)
    before = checkout.index(limits=Limits(detection_s=0.01))
    checkout.write("src/app.py", APP.replace("request", "message"))
    os.remove(os.path.join(checkout.root, "README.md"))
    checkout.commit()
    now = checkout.index()

    with checkout.archive() as archive:
        recorded = recorded_state(archive, before.id)

    assert now.id != before.id
    assert recorded == before
    assert read_back(checkout, recorded) == read_back(checkout, before)


def test_state_the_archive_does_not_record_is_not_given(checkout: Any) -> None:
    every_kind_of_file(checkout)
    checkout.index()

    with checkout.archive() as archive:
        assert recorded_state(archive, "0" * 64) is None


@pytest.mark.parametrize(
    "damage",
    [
        "UPDATE state_documents SET path_status = 'renamed' WHERE path_status IS NOT NULL",
        "UPDATE state_documents SET exclusion = 'unwanted' WHERE exclusion IS NOT NULL",
        "UPDATE state_documents SET path = x'ff' WHERE path = CAST('README.md' AS BLOB)",
        "UPDATE state_documents SET format = NULL WHERE path = CAST('src/app.py' AS BLOB)",
        # The hidden form a document was read in is no longer there.
        "DELETE FROM doc_obscured WHERE path = CAST('src/app.py' AS BLOB)",
    ],
)
def test_state_the_archive_cannot_give_back_whole_is_refused(
    checkout: Any, damage: str
) -> None:
    every_kind_of_file(checkout)
    state = checkout.index(limits=Limits(detection_s=0.01))

    with checkout.archive() as archive:
        with archive.database.transaction() as connection:
            connection.execute(damage)
        with pytest.raises(StateUnreadable) as refused:
            recorded_state(archive, state.id)

    assert (refused.value.state, refused.value.__cause__) == (state.id, None)
