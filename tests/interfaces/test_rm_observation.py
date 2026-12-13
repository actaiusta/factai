"""`factai rm O-…`: an observation removed whole, and the findings it leaves standing."""

import io
import json
import sqlite3
from typing import Any

import pytest

from factai.store import removal

FILES = {
    "src/app.py": "def run():\n    return 1\n\n\ndef stop():\n    return 0\n",
    "notes.md": "# Notes\n",
}
RUN = {
    "statement": "run returns 1 and is defined.",
    "citations": [{"quote": "def run():"}, {"quote": "return 1"}],
}
# The same finding as another reply writes it, citing in the other order: the anchors
# of a finding keep the order of the file.
RUN_AGAIN = {
    "statement": "run  returns 1 and is defined.",
    "citations": [{"quote": "return 1"}, {"quote": "def run():"}],
}
STOP = {"statement": "stop returns 0.", "citations": [{"quote": "return 0"}]}


class Typed(io.StringIO):
    """What a person types at a terminal."""

    def isatty(self) -> bool:
        return True


def asked(factai: Any, question: str, *claims: object) -> dict[str, Any]:
    ran = factai(
        "ask",
        question,
        "--from",
        "app.py",
        "--format",
        "json",
        environment=factai.model_environment,
        replies=[factai.answer(*claims)],
    )
    assert ran.code == 0
    return dict(json.loads(ran.out))


def kept_texts(checkout: Any) -> set[str]:
    (archive,) = (checkout.data / "factai" / "corpora").iterdir()
    return {path.parent.name + path.name for path in (archive / "blobs").rglob("*/*")}


def finding_json(factai: Any, name: str) -> dict[str, Any]:
    ran = factai("why", name, "--format", "json")
    assert ran.code == 0, ran.err
    (found,) = json.loads(ran.out)["findings"]
    return dict(found)


@pytest.fixture
def two_observations(checkout: Any, factai: Any) -> tuple[str, str, str, str]:
    """The first observation alone supports one finding; both support another.

    Return the two observations, the finding they share and the one of the first.
    """
    for path, content in FILES.items():
        checkout.write(path, content)
    checkout.commit()
    first = asked(factai, "What does app do?", RUN, STOP)
    checkout.write("notes.md", "# Notes\n\nMore.\n")
    checkout.commit()
    second = asked(factai, "Is run defined?", RUN_AGAIN)
    shared, alone = (one["id"] for one in first["findings"])
    if alone == second["findings"][0]["id"]:
        shared, alone = alone, shared
    assert second["findings"][0]["id"] == shared
    return first["observation"]["id"], second["observation"]["id"], shared, alone


def test_removal_shows_what_goes_and_what_stays_then_removes(
    factai: Any, two_observations: tuple[str, str, str, str]
) -> None:
    first, second, shared, alone = two_observations

    ran = factai("rm", first, "--yes")

    assert ran.code == 0, ran.err
    lines = ran.out.splitlines()
    assert lines[0].startswith(first[:6])
    assert lines[0].endswith('   "What does app do?"')
    assert lines[1].startswith("Removes    2 claims · 1 reading · ")
    assert lines[2] == f"Findings   {alone[:6]}: gone, no other support"
    assert lines[3] == f"           {shared[:6]}: stays, supported by {second[:6]}"
    assert lines[4] == f"Removed {first[:6]}."
    assert factai("why", alone).code == 1
    assert factai("why", first).code == 1


def test_a_finding_that_stays_takes_its_claim_from_the_observation_that_remains(
    factai: Any, two_observations: tuple[str, str, str, str]
) -> None:
    first, second, shared, _ = two_observations
    before = finding_json(factai, shared)
    shown = json.loads(factai("why", second, "--format", "json").out)
    second_state = shown["data"]["observations"][0]["state"]

    assert factai("rm", first, "--yes").code == 0

    after = finding_json(factai, shared)
    assert after["id"] == shared
    assert after["statement"] == RUN_AGAIN["statement"]
    assert after["first_seen"] == second_state != before["first_seen"]
    assert (
        [one["quote"] for one in after["anchors"]]
        == [one["quote"] for one in before["anchors"]]
        == ["def run():", "return 1"]
    )
    assert {one["state"] for one in after["anchors"]} == {second_state}


def test_texts_the_other_observation_uses_are_kept_and_it_still_reads_them(
    checkout: Any, factai: Any, two_observations: tuple[str, str, str, str]
) -> None:
    first, second, _, _ = two_observations
    before = kept_texts(checkout)

    ran = factai("rm", first, "--yes", "--format", "json")

    removed = json.loads(ran.out)["data"]["observation"]
    after = kept_texts(checkout)
    # The reply of the first is its own; the text read and the instructions are shared.
    assert len(before - after) == removed["texts"] >= 1
    assert removed["bytes"] > 0
    shown = factai("why", second, "--text")
    assert shown.code == 0, shown.err
    assert "def run():" in shown.out


def test_json_names_whole_what_goes_and_what_stays(
    factai: Any, two_observations: tuple[str, str, str, str]
) -> None:
    first, _, shared, alone = two_observations

    envelope = json.loads(factai("rm", first, "--yes", "--format", "json").out)

    assert (envelope["command"], envelope["state"]) == ("rm", None)
    removed = envelope["data"]["observation"]
    assert (removed["id"], removed["claims"], removed["readings"]) == (first, 2, 1)
    assert (removed["findings_gone"], removed["findings_kept"]) == ([alone], [shared])


def test_removing_the_last_support_removes_the_finding_too(
    factai: Any, two_observations: tuple[str, str, str, str]
) -> None:
    first, second, shared, _ = two_observations
    assert factai("rm", first, "--yes").code == 0

    ran = factai("rm", second, "--yes")

    assert f"Findings   {shared[:6]}: gone, no other support" in ran.out.splitlines()
    assert factai("why", shared).code == 1
    assert "Knowledge  valid 0 · decayed 0 · pending 0" in factai("status").out


@pytest.mark.parametrize(("typed", "removed"), [("yes\n", True), ("no\n", False)])
def test_a_person_confirms_the_observation_shown(
    factai: Any, two_observations: tuple[str, str, str, str], typed: str, removed: bool
) -> None:
    first, _, _, _ = two_observations

    ran = factai("rm", first[:6], stdin=Typed(typed))

    assert ran.code == 0
    assert ran.err.endswith(
        "Remove it? The observation and its kept texts cannot be recovered. [y/N] "
    )
    assert ran.out.splitlines()[-1] == (
        f"Removed {first[:6]}." if removed else "Nothing removed."
    )
    assert (factai("why", first).code == 1) is removed


@pytest.mark.parametrize(
    ("written", "expected"),
    [
        (
            "F-1a2b",
            (
                "factai: a finding stays while an observation supports it;"
                " remove an observation instead.\n"
                "factai why F-1a2b lists the observations that support it.\n"
            ),
        ),
        (
            "A-1a2b.1",
            (
                "factai: a claim is part of the reply of its observation;"
                " remove the observation instead.\n"
                "factai why A-1a2b.1 names it.\n"
            ),
        ),
        (
            "app.py",
            (
                "factai: rm takes the name of an observation, O-….\n"
                "List the observations with factai findings.\n"
            ),
        ),
    ],
)
def test_only_an_observation_is_removed_by_name(
    factai: Any,
    two_observations: tuple[str, str, str, str],
    written: str,
    expected: str,
) -> None:
    ran = factai("rm", written, "--yes")

    assert (ran.code, ran.out, ran.err) == (1, "", expected)


def test_gone_and_an_observation_are_different_forms(
    factai: Any, two_observations: tuple[str, str, str, str]
) -> None:
    first, _, _, _ = two_observations

    ran = factai("rm", first, "--gone", "--yes")

    assert (ran.code, ran.err) == (
        1,
        "factai: --gone and an observation are different forms; use one.\n",
    )


def test_an_observation_the_archive_does_not_have_is_said(
    factai: Any, two_observations: tuple[str, str, str, str]
) -> None:
    ran = factai("rm", "O-0000", "--yes")

    assert ran.code == 1
    assert ran.err.startswith("factai: no name of the archive starts so.\n")


def test_without_an_archive_no_observation_is_removed_and_none_is_made(
    checkout: Any, factai: Any
) -> None:
    for path, content in FILES.items():
        checkout.write(path, content)
    checkout.commit()

    ran = factai("rm", "O-1a2b", "--yes")
    envelope = json.loads(factai("rm", "O-1a2b", "--yes", "--format", "json").out)

    assert (ran.code, ran.out) == (0, "No archive for this repository.\n")
    assert envelope["data"] == {"observation": None}
    assert not (checkout.data / "factai" / "corpora").exists()


def test_an_observation_is_not_removed_under_a_command_that_uses_the_archive(
    checkout: Any,
    factai: Any,
    two_observations: tuple[str, str, str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first, _, _, _ = two_observations
    monkeypatch.setattr(removal, "IN_USE_WAIT_SECONDS", 0.2)

    with checkout.archive():
        ran = factai("rm", first, "--yes")

    assert ran.code == 1
    assert ran.err == (
        "factai: another factai command is using the archive.\n"
        "Run factai rm again when it ends.\n"
    )
    assert factai("why", first).code == 0


def test_no_text_is_removed_while_another_record_cannot_be_read(
    checkout: Any, factai: Any, two_observations: tuple[str, str, str, str]
) -> None:
    """A record that cannot be read may name any text: none is taken from under it."""
    first, second, _, _ = two_observations
    (archive,) = (checkout.data / "factai" / "corpora").iterdir()
    database = sqlite3.connect(archive / "factai.db")
    with database:
        database.execute(
            "UPDATE observations SET identity = 'not an identity' WHERE id = ?",
            (second,),
        )
    database.close()
    before = kept_texts(checkout)

    ran = factai("rm", first, "--yes", "--format", "json")

    assert ran.code == 0, ran.err
    assert json.loads(ran.out)["data"]["observation"]["texts"] == 0
    assert kept_texts(checkout) == before
