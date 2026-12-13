"""Tests of the state of a repository, on repositories made with git."""

import os
import sqlite3
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

from factai.corpus import (
    Exclusion,
    FormatReason,
    Limits,
    NonDocument,
    NotDocument,
    PathStatus,
    indexing,
)
from factai.corpus.identity import uncommitted_fingerprint
from factai.store.tables import observations as observation_tables
from factai.store.tables import states as state_tables

APP = '''"""An application."""

import os


class Session:
    def send(self, request):
        return request
'''
README = "# Project\n\nIntro.\n\n## Usage\n\nRun it.\n"
TOKEN = "ghp_" + "a1B2c3D4e5F6g7H8i9J0" + "k1L2m3N4o5P6q7R8"
PRIVATE_KEY = (
    "-----BEGIN RSA PRIVATE KEY-----\n"
    "MIIEowIBAAKCAQEAt5yrcHAAjhglnCEn6yecMWPeUXcMyo0+itXrLlkpcKIIyqPw\n"
    "-----END RSA PRIVATE KEY-----"
)


def committed(checkout: Any) -> str:
    checkout.write("src/app.py", APP)
    checkout.write("README.md", README)
    checkout.write("notes.txt", "Some notes.\n")
    return str(checkout.commit())


class Analyses:
    """Stands where the analysis is called, to see what is asked of it."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.subjects: list[Any] = []
        real = indexing.analyse

        def noted(subjects: Any, *arguments: Any) -> Any:
            self.subjects.extend(subjects)
            return real(subjects, *arguments)

        monkeypatch.setattr(indexing, "analyse", noted)

    def asked(self) -> dict[str, tuple[bool, bool]]:
        """For each document analysed: whether its tree and its reserved text were known."""
        asked = {
            one.path: (one.structure is not None, one.detection is not None)
            for one in self.subjects
        }
        self.subjects.clear()
        return asked


def test_checkout_without_changes_is_the_state_of_its_commit(checkout: Any) -> None:
    checkout.write("docs/logo.svg", "<svg/>\n")
    checkout.write("uv.lock", "version = 1\n")
    checkout.write("image.png", b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR")
    revision = committed(checkout)

    state = checkout.index()

    assert (state.id, state.revision, state.uncommitted) == (revision, revision, None)
    assert [
        (one.path, one.format, one.exclusion, one.readable) for one in state.documents
    ] == [
        ("README.md", "markdown", None, True),
        ("docs/logo.svg", "text", Exclusion.NOT_FOR_READING, False),
        ("notes.txt", "text", None, True),
        ("src/app.py", "python", None, True),
        ("uv.lock", "text", Exclusion.LOCKFILE, False),
    ]
    assert state.non_documents == (NonDocument(b"image.png", NotDocument.BINARY, None),)
    assert state.deleted == ()


def test_changes_not_committed_are_part_of_the_state(checkout: Any) -> None:
    checkout.write(".gitignore", "ignored.txt\n")
    revision = committed(checkout)
    checkout.write("src/app.py", APP + "\n\nVERSION = 2\n")
    checkout.write("new.md", "# New\n")
    checkout.write("ignored.txt", "Git ignores this, and so does factai.\n")
    os.remove(checkout.root / "notes.txt")

    state = checkout.index()

    by_path = {one.path: one for one in state.documents}
    assert state.id == f"{revision}+{state.uncommitted}"
    assert "ignored.txt" not in by_path and "notes.txt" not in by_path
    assert {path: one.status for path, one in by_path.items()} == {
        ".gitignore": None,
        "README.md": None,
        "new.md": PathStatus.ADDED,
        "src/app.py": PathStatus.MODIFIED,
    }
    assert state.deleted == (b"notes.txt",)
    assert state.uncommitted == uncommitted_fingerprint(
        [
            (b"new.md", PathStatus.ADDED, by_path["new.md"].obscured_fingerprint),
            (b"notes.txt", PathStatus.DELETED, None),
            (
                b"src/app.py",
                PathStatus.MODIFIED,
                by_path["src/app.py"].obscured_fingerprint,
            ),
        ]
    )


def test_staging_a_change_does_not_make_another_state(checkout: Any) -> None:
    """Changes in the index and changes in the working folder are not told apart."""
    committed(checkout)
    checkout.write("src/app.py", APP + "\n\nVERSION = 2\n")
    checkout.write("new.md", "# New\n")
    unstaged = checkout.index()

    checkout.git("add", "-A")

    assert checkout.index() == unstaged


def test_file_only_in_the_index_is_not_of_the_state(checkout: Any) -> None:
    revision = committed(checkout)
    checkout.write("ghost.txt", "Added to the index, then removed.\n")
    checkout.git("add", "ghost.txt")
    os.remove(checkout.root / "ghost.txt")

    state = checkout.index()

    assert state.id == revision
    assert state.deleted == ()


def test_identity_follows_the_content_of_the_changes_and_nothing_else(
    new_checkout: Any,
) -> None:
    """Not the machine, the folder or the time: two copies with the same changes are one state."""
    first, second = new_checkout(), new_checkout()
    for checkout in (first, second):
        committed(checkout)
        checkout.write("src/app.py", APP + "\n\nVERSION = 2\n")
    second.moment += timedelta(days=30)

    one, other = first.index(), second.index()
    second.write("src/app.py", APP + "\n\nVERSION = 3\n")
    changed = second.index()
    second.write("src/app.py", APP)
    reverted = second.index()

    assert one == other
    assert changed.revision == one.revision and changed.id != one.id
    assert reverted.id == reverted.revision


def test_two_indexings_of_the_same_content_keep_the_same_things(
    new_checkout: Any,
) -> None:
    """Nothing kept depends on chance, on the order of the processes or on the folder."""
    kept = []
    for checkout in (new_checkout(), new_checkout()):
        checkout.write("config.py", f'TOKEN = "{TOKEN}"\n')
        committed(checkout)
        checkout.write("new.md", "# New\n\n## Part\n")
        checkout.index()
        with checkout.archive() as archive:
            database = sqlite3.connect(archive.folder / "factai.db")
            tables = [
                database.execute(statement).fetchall()
                for statement in (
                    "SELECT * FROM doc_structure ORDER BY 1, 2",
                    "SELECT * FROM doc_detection ORDER BY 1, 2",
                    "SELECT * FROM doc_obscured ORDER BY 1, 2",
                    "SELECT * FROM states ORDER BY 1, 2",
                    "SELECT * FROM state_documents ORDER BY 1, 2",
                )
            ]
            database.close()
            texts = sorted(
                file.name
                for file in (archive.folder / "blobs").rglob("*")
                if file.is_file()
            )
        kept.append((tables, texts))

    assert kept[0] == kept[1]
    assert len(kept[0][0][2]) == 5


def test_identity_and_positions_do_not_tell_how_long_a_secret_is(
    new_checkout: Any,
) -> None:
    """The same state with a short password and with a long one: nothing that leaves differs."""
    states = []
    for password in ("Girasole2019", "Girasole2019-con-molte-altre-parole-in-coda"):
        checkout = new_checkout()
        committed(checkout)
        checkout.write(
            "settings.py",
            f'password = "{password}"\n\n\ndef connect():\n    return password\n',
        )
        state = checkout.index()
        units = checkout.units(state, "settings.py")
        shown = checkout.text(state, "main:settings.py")
        assert password not in shown.text
        states.append((state.id, units, shown.text, shown.fingerprint))

    assert states[0] == states[1]
    assert "‹reserved: secret value #1›" in states[0][2]


def test_secret_in_what_a_name_is_made_of_is_in_no_key(checkout: Any) -> None:
    """A title, and the condition that tells apart two definitions of one name."""
    checkout.write("docs/setup.md", f"# Setup\n\n## Use {TOKEN} to sign in\n\nText.\n")
    checkout.write(
        "src/handlers.py",
        f'import os\n\nif os.environ.get("KEY") == "{TOKEN}":\n'
        "    def handler():\n        return 1\nelse:\n"
        "    def handler():\n        return 2\n",
    )
    committed(checkout)

    state = checkout.index()

    keys = [
        unit.key
        for path in ("docs/setup.md", "src/handlers.py")
        for unit in checkout.units(state, path)
    ]
    assert len(keys) == 6
    assert not any(TOKEN in key or TOKEN[:8] in key for key in keys)
    assert sum("…" in key for key in keys) >= 2


def test_no_reserved_text_is_kept_in_the_archive(checkout: Any) -> None:
    secrets = (TOKEN, "Girasole2019", PRIVATE_KEY.splitlines()[1])
    checkout.write("config.py", f'TOKEN = "{TOKEN}"\npassword = "Girasole2019"\n')
    checkout.write("deploy/key.pem", PRIVATE_KEY + "\n")
    checkout.write("docs/setup.md", f"# Setup\n\nExport `{TOKEN}` first.\n")
    committed(checkout)
    checkout.write("local.env", f"API_TOKEN={TOKEN}\n")

    state = checkout.index()
    for path in ("config.py", "deploy/key.pem", "docs/setup.md", "local.env"):
        checkout.units(state, path)

    kept = checkout.kept_bytes()
    assert "‹reserved: known token #1›".encode() in kept
    assert "‹reserved: private key #1›".encode() in kept
    for secret in secrets:
        assert secret.encode() not in kept


def test_link_out_of_the_repository_is_listed_and_never_read(
    checkout: Any, tmp_path: Path
) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "private.txt").write_text("OUTSIDE-TEXT-5e1b of another project\n")
    (checkout.root / "link.txt").symlink_to(outside / "private.txt")
    (checkout.root / "linked").symlink_to(outside)
    checkout.write("large.txt", "0123456789abcde\n" * (3 * 1024 * 1024 // 16))
    committed(checkout)

    state = checkout.index()

    assert (
        NonDocument(b"link.txt", NotDocument.NOT_REGULAR, None) in state.non_documents
    )
    assert NonDocument(b"linked", NotDocument.NOT_REGULAR, None) in state.non_documents
    large = state.document("large.txt")
    assert large is not None and large.exclusion is Exclusion.TOO_LARGE
    assert b"OUTSIDE-TEXT-5e1b" not in checkout.kept_bytes()


def test_link_changes_the_state_only_when_it_points_elsewhere(checkout: Any) -> None:
    (checkout.root / "current").symlink_to("notes.txt")
    revision = committed(checkout)
    unchanged = checkout.index()

    os.remove(checkout.root / "current")
    (checkout.root / "current").symlink_to("README.md")
    moved = checkout.index()

    assert unchanged.id == revision
    assert moved.non_documents == (
        NonDocument(b"current", NotDocument.NOT_REGULAR, PathStatus.MODIFIED),
    )
    assert moved.uncommitted == uncommitted_fingerprint(
        [(b"current", PathStatus.MODIFIED, "not_regular")]
    )


def test_file_whose_name_cannot_be_written_in_a_key_has_no_unit(checkout: Any) -> None:
    """A key is written in lines of the prompt: a line end in it would add lines to the prompt."""
    committed(checkout)
    names = [b"two\nlines.md", b"scope::name.md", b"=== END INPUT.md"]
    for name in names:
        with open(os.path.join(os.fsencode(checkout.root), name), "wb") as file:
            file.write(b"# Title\n")

    state = checkout.index()

    assert state.non_documents == tuple(
        NonDocument(name, NotDocument.UNSUPPORTED_PATH, PathStatus.ADDED)
        for name in sorted(names)
    )
    assert [one.path for one in state.documents] == [
        "README.md",
        "notes.txt",
        "src/app.py",
    ]
    assert state.uncommitted == uncommitted_fingerprint(
        [(name, PathStatus.ADDED, "unsupported_path") for name in names]
    )


def test_file_whose_name_is_not_utf8_has_no_unit(
    checkout: Any, names_beyond_utf8: bool
) -> None:
    """A key is text: a name that is not text cannot be written in one."""
    if not names_beyond_utf8:
        pytest.skip("this file system takes only names in UTF-8")
    committed(checkout)
    name = b"caf\xe9.md"
    with open(os.path.join(os.fsencode(checkout.root), name), "wb") as file:
        file.write(b"# Title\n")

    state = checkout.index()

    assert state.non_documents == (
        NonDocument(name, NotDocument.UNSUPPORTED_PATH, PathStatus.ADDED),
    )
    assert [one.path for one in state.documents] == [
        "README.md",
        "notes.txt",
        "src/app.py",
    ]
    assert state.uncommitted == uncommitted_fingerprint(
        [(name, PathStatus.ADDED, "unsupported_path")]
    )


def test_document_whose_reserved_text_cannot_be_found_is_not_readable(
    checkout: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Until its reserved text is known, all of it is reserved; the other documents go on."""
    committed(checkout)
    checkout.write("large.txt", "word " * 400_000)

    state = checkout.index(limits=Limits(detection_s=0.01))

    large = state.document("large.txt")
    assert large is not None
    assert (large.readable, large.obscured_fingerprint) == (False, None)
    assert state.uncommitted == uncommitted_fingerprint(
        [(b"large.txt", PathStatus.ADDED, "not readable")]
    )
    (root,) = checkout.units(state, "large.txt")
    assert (root.key, root.has_text, root.interval, root.fingerprint) == (
        "main:large.txt",
        False,
        None,
        None,
    )
    assert b"word word" not in checkout.kept_bytes()
    app = state.document("src/app.py")
    assert app is not None and app.readable

    # It stays so: the failed search is kept, and is not paid again at every command.
    analyses = Analyses(monkeypatch)
    assert checkout.index() == state
    assert analyses.asked() == {}


def test_text_not_written_in_its_format_is_a_plain_text_with_the_reason(
    checkout: Any,
) -> None:
    checkout.write("src/broken.py", "def broken(:\n    pass\n")
    committed(checkout)

    state = checkout.index()

    broken = state.document("src/broken.py")
    assert broken is not None
    assert (broken.format, broken.format_reason) == ("text", FormatReason.PARSE_ERROR)
    assert [unit.key for unit in checkout.units(state, "src/broken.py")] == [
        "main:src/broken.py"
    ]


def test_second_indexing_analyses_nothing(
    checkout: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    committed(checkout)
    analyses = Analyses(monkeypatch)

    first = checkout.index()
    asked_first = analyses.asked()
    second = checkout.index()

    assert sorted(asked_first) == ["README.md", "notes.txt", "src/app.py"]
    assert analyses.asked() == {}
    assert second == first


def test_change_recomputes_only_what_depends_on_what_changed(
    checkout: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    committed(checkout)
    checkout.index()
    analyses = Analyses(monkeypatch)

    # A file moved: its tree and its reserved text are those of its content.
    checkout.git("mv", "src/app.py", "src/main.py")
    checkout.index()
    moved = analyses.asked()

    # A file changed: only that file is analysed.
    checkout.write("README.md", README + "\n## More\n")
    checkout.index()
    changed = analyses.asked()

    # Other rules: the reserved text is searched again in every document, no tree is redone.
    monkeypatch.setattr(indexing, "INCLUDED_RULES_VERSION", 3)
    monkeypatch.setattr("factai.corpus.identity.INCLUDED_RULES_VERSION", 3)
    checkout.index()
    other_rules = analyses.asked()

    assert moved == {"src/main.py": (True, True)}
    assert changed == {"README.md": (False, False)}
    assert other_rules == {
        "README.md": (True, False),
        "notes.txt": (False, False),
        "src/main.py": (True, False),
    }


def test_state_is_recorded_once_with_the_moment_it_was_first_indexed(
    checkout: Any,
) -> None:
    checkout.write("image.png", b"\x89PNG\0")
    committed(checkout)
    checkout.write("new.md", "# New\n")
    os.remove(checkout.root / "notes.txt")
    state = checkout.index()
    checkout.moment += timedelta(hours=5)
    checkout.index()

    with checkout.archive() as archive, archive.database.reading() as connection:
        recorded = state_tables.read_state(connection, state.id)
        files = state_tables.read_state_files(connection, state.id)

    assert recorded == state_tables.StoredState(
        state.id, state.revision, state.uncommitted, "sha1", "2026-11-14T09:30:00+00:00"
    )
    assert [
        (file.path, file.format, file.not_document, file.readable, file.path_status)
        for file in files
    ] == [
        (b"README.md", "markdown", None, True, None),
        (b"image.png", None, "binary", None, None),
        (b"new.md", "markdown", None, True, "added"),
        (b"notes.txt", None, None, None, "deleted"),
        (b"src/app.py", "python", None, True, None),
    ]
    new = state.document("new.md")
    assert new is not None
    assert files[2].obscured_fingerprint == new.obscured_fingerprint


def recorded_states(checkout: Any) -> set[str]:
    with checkout.archive() as archive, archive.database.reading() as connection:
        return {state for (state,) in connection.execute("SELECT id FROM states")}


def test_states_no_observation_refers_to_are_kept_only_while_among_the_last_eight(
    checkout: Any,
) -> None:
    committed(checkout)
    indexed = []
    for hour in range(11):
        checkout.write("notes.txt", f"Notes of hour {hour}.\n")
        checkout.moment += timedelta(hours=1)
        indexed.append(checkout.index().id)
        if hour == 0:
            cite(checkout, indexed[0])

    assert recorded_states(checkout) == {indexed[0], *indexed[-8:]}


def cite(checkout: Any, state: str) -> None:
    """Record an observation made in a state, as an `ask` would."""
    observation = observation_tables.StoredObservation(
        "O-000000000001",
        "1" * 64,
        1,
        state,
        "5" * 64,
        "{}",
        "complete",
        None,
        "t",
        "0.1.0",
    )
    with checkout.archive() as archive, archive.database.transaction() as connection:
        observation_tables.write_observation(connection, observation, (), (), ())


def test_text_keeps_its_line_ends_and_loses_only_the_byte_order_mark(
    checkout: Any,
) -> None:
    checkout.write("windows.txt", "\ufeffprima riga\r\nseconda riga\r\n")
    committed(checkout)

    state = checkout.index()

    assert (
        checkout.text(state, "main:windows.txt").text
        == "prima riga\r\nseconda riga\r\n"
    )
