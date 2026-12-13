"""Tests of the units of a state and of their text as it may be shown."""

import hashlib
import shutil
from typing import Any

import pytest

from factai.corpus import (
    NothingToShow,
    Position,
    Replacement,
    offset_in_document,
    offset_in_text,
)
from factai.packs import Kind

TOKEN = "ghp_" + "a1B2c3D4e5F6g7H8i9J0" + "k1L2m3N4o5P6q7R8"
APP = f'''"""An application."""

TOKEN = "{TOKEN}"


class Session:
    retries = 3

    def send(self, request):
        return request
'''
GUIDE = "# Guide\n\nIntro.\n\n## Install\n\nSteps.\n\n### On Linux\n\nMore.\n\n## Use\n\nRun.\n"
PLACEHOLDER = "‹reserved: known token #1›"


@pytest.fixture
def indexed(checkout: Any) -> Any:
    checkout.write("src/app.py", APP)
    checkout.write("docs/guide.md", GUIDE)
    checkout.write("logo.svg", "<svg/>\n")
    checkout.commit()
    return checkout, checkout.index()


def test_units_of_a_document_are_its_tree_with_keys_that_name_each(
    indexed: Any,
) -> None:
    checkout, state = indexed

    units = checkout.units(state, "src/app.py")

    assert [
        (unit.key, unit.position, unit.kind, unit.subtype, unit.container, unit.lines)
        for unit in units
    ] == [
        ("main:src/app.py", Position.ROOT, Kind.NAMESPACE, "module", None, (1, 10)),
        (
            "main:src/app.py::TOKEN",
            Position.INNER,
            Kind.VALUE,
            "constant",
            "main:src/app.py",
            (3, 3),
        ),
        (
            "main:src/app.py::Session",
            Position.INNER,
            Kind.TYPE,
            "class",
            "main:src/app.py",
            (6, 10),
        ),
        (
            "main:src/app.py::Session.retries",
            Position.INNER,
            Kind.VALUE,
            "variable",
            "main:src/app.py::Session",
            (7, 7),
        ),
        (
            "main:src/app.py::Session.send",
            Position.INNER,
            Kind.CALLABLE,
            "method",
            "main:src/app.py::Session",
            (9, 10),
        ),
    ]
    document = state.document("src/app.py")
    assert {unit.document for unit in units} == {"src/app.py"}
    assert {unit.producer for unit in units} == {document.producer}


def test_sections_are_named_by_their_titles(indexed: Any) -> None:
    checkout, state = indexed

    units = checkout.units(state, "docs/guide.md")

    assert [(unit.key, unit.kind, unit.container) for unit in units] == [
        ("main:docs/guide.md", Kind.SECTION, None),
        ("main:docs/guide.md::guide", Kind.SECTION, "main:docs/guide.md"),
        ("main:docs/guide.md::install", Kind.SECTION, "main:docs/guide.md::guide"),
        ("main:docs/guide.md::on-linux", Kind.SECTION, "main:docs/guide.md::install"),
        ("main:docs/guide.md::use", Kind.SECTION, "main:docs/guide.md::guide"),
    ]


def test_text_of_a_unit_is_its_stretch_of_the_document_with_the_reserved_text_hidden(
    indexed: Any,
) -> None:
    checkout, state = indexed
    hidden = APP.replace(TOKEN, PLACEHOLDER)

    with checkout.reader(state) as reader:
        units = reader.units("src/app.py")
        shown = [reader.text(unit) for unit in units]

    assert shown[0].text == hidden
    for unit, text in zip(units, shown, strict=True):
        # Positions are counted in the hidden form, and the fingerprint is taken on it.
        assert text.text == hidden[unit.interval[0] : unit.interval[1]]
        assert unit.fingerprint == text.fingerprint
        assert text.fingerprint == hashlib.sha256(text.text.encode()).hexdigest()
    assert shown[1].text == f'TOKEN = "{PLACEHOLDER}"'
    assert shown[4].text == "def send(self, request):\n        return request"


def test_what_was_replaced_is_told_with_its_place_in_the_file(indexed: Any) -> None:
    """Kept in the archive to know later what was shown: it tells the length of the secret."""
    checkout, state = indexed
    replaced = Replacement(APP.index(TOKEN), APP.index(TOKEN) + len(TOKEN), PLACEHOLDER)

    with checkout.reader(state) as reader:
        module, token, session, *_ = reader.units("src/app.py")
        shown = [reader.text(unit).replaced for unit in (module, token, session)]

    assert shown == [(replaced,), (replaced,), ()]


def test_number_of_reserved_stretches_of_a_unit_is_known_without_its_text(
    checkout: Any,
) -> None:
    checkout.write(
        "settings.py",
        f"class Keys:\n    first = '{TOKEN}'\n\n\ndef plain():\n    return 1\n\n\nlast = '{TOKEN}'\n",
    )
    checkout.write("uv.lock", f"token = '{TOKEN}'\n")
    checkout.commit()
    state = checkout.index()

    with checkout.reader(state) as reader:
        counts = {
            unit.key: reader.reserved_in(unit)
            for path in ("settings.py", "uv.lock")
            for unit in reader.units(path)
        }

    assert counts == {
        "main:settings.py": 2,
        "main:settings.py::Keys": 1,
        "main:settings.py::Keys.first": 1,
        "main:settings.py::plain": 0,
        "main:settings.py::last": 1,
        "main:uv.lock": 0,
    }


def test_empty_file_has_a_text_to_show_and_nothing_reserved(checkout: Any) -> None:
    """An empty text hides nothing: said to be reserved, it would point at a secret."""
    checkout.write("pkg/__init__.py", "")
    checkout.write("empty.txt", "")
    checkout.commit()
    state = checkout.index()

    with checkout.reader(state) as reader:
        roots = [reader.unit("main:pkg/__init__.py"), reader.unit("main:empty.txt")]
        shown = [reader.text(root) for root in roots if root is not None]

    assert [root is not None and root.has_text for root in roots] == [True, True]
    assert [(one.text, one.replaced) for one in shown] == [("", ()), ("", ())]


def test_unit_that_is_all_reserved_has_no_text_to_show(checkout: Any) -> None:
    """A key that is never closed is reserved to the end of the text, sections included."""
    checkout.write(
        "notes.md",
        "# Notes\n\n-----BEGIN PRIVATE KEY-----\n"
        "MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQC7VJTUt9Us8cKj\n\n"
        "## Later\n\nMore text.\n",
    )
    checkout.commit()
    state = checkout.index()

    with checkout.reader(state) as reader:
        units = reader.units("notes.md")
        hidden = [unit for unit in units if not unit.has_text]
        with pytest.raises(NothingToShow) as refused:
            reader.text(hidden[0])
        whole = reader.text(units[0])

    assert len(units) == 3
    assert [unit.key for unit in hidden] == [refused.value.key]
    assert "\u2026" in hidden[0].key
    # The six line ends of the reserved part stay: the text has the lines of the file.
    assert whole.text == "# Notes\n\n\u2039reserved: private key #1\u203a" + "\n" * 6


CUT = (
    "# Notes\n\n-----BEGIN PRIVATE KEY-----\n"
    "MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQC7VJTUt9Us8cKj\n"
    "## Later\n"
    "MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQC7VJTUt9Us8cKj\n"
    "-----END PRIVATE KEY-----\nAfter the key.\n\nMore text.\n"
)


def test_every_character_of_a_text_is_found_again_in_the_document_it_comes_from(
    checkout: Any,
) -> None:
    """A section that starts inside a reserved stretch lacks the line ends before it."""
    checkout.write("notes.md", CUT)
    checkout.write("src/app.py", APP)
    checkout.commit()
    state = checkout.index()

    with checkout.reader(state) as reader:
        later = reader.unit("main:notes.md::\u2026")
        assert later is not None and later.interval is not None
        cut = reader.text(later)
        whole_notes = reader.hidden_text("notes.md")
        whole_app = reader.hidden_text("src/app.py")
        found_again = []
        for path in ("notes.md", "src/app.py"):
            document = reader.hidden_text(path)
            for unit in reader.units(path):
                assert unit.interval is not None
                shown = reader.text(unit)
                found_again.append(
                    all(
                        document[unit.interval[0] + offset_in_document(shown, at)]
                        == character
                        and offset_in_text(
                            shown.text,
                            shown.dropped_after_first,
                            offset_in_document(shown, at),
                        )
                        == at
                        for at, character in enumerate(shown.text)
                    )
                )

    placeholder = "\u2039reserved: private key #1\u203a"
    assert whole_notes == (
        f"# Notes\n\n{placeholder}\n\n\n\n\nAfter the key.\n\nMore text.\n"
    )
    assert cut.text == f"{placeholder}\n\n\nAfter the key.\n\nMore text.\n"
    assert (cut.dropped_after_first, later.lines) == (2, (5, 10))
    assert found_again == [True] * len(found_again) and len(found_again) > 6
    assert TOKEN not in whole_app and PLACEHOLDER in whole_app


def test_whole_text_of_a_document_that_is_not_read_is_not_given(checkout: Any) -> None:
    checkout.write("uv.lock", "version = 1\n")
    checkout.commit()
    state = checkout.index()

    with checkout.reader(state) as reader, pytest.raises(NothingToShow) as refused:
        reader.hidden_text("uv.lock")

    assert refused.value.key == "main:uv.lock"


def test_excluded_document_has_only_its_root_and_nothing_to_show(indexed: Any) -> None:
    checkout, state = indexed

    with checkout.reader(state) as reader:
        (root,) = reader.units("logo.svg")
        with pytest.raises(NothingToShow):
            reader.text(root)

    assert (root.key, root.position, root.kind, root.subtype) == (
        "main:logo.svg",
        Position.ROOT,
        Kind.TEXT,
        "text",
    )
    assert (root.interval, root.lines, root.fingerprint, root.has_text) == (
        None,
        None,
        None,
        False,
    )


@pytest.mark.parametrize(
    "key",
    [
        "main:src/app.py::Session.close",
        "main:src/other.py",
        "main:src/app.py::",
        "src/app.py::Session",
        "other:src/app.py",
        "main:",
        "",
    ],
)
def test_key_of_no_unit_of_the_state_finds_nothing(indexed: Any, key: str) -> None:
    checkout, state = indexed

    with checkout.reader(state) as reader:
        assert reader.unit(key) is None
        assert reader.unit("main:src/app.py::Session.send") is not None


def test_key_stays_the_same_when_lines_are_added_above_its_unit(indexed: Any) -> None:
    checkout, state = indexed
    before = checkout.units(state, "src/app.py")
    checkout.write(
        "src/app.py", APP.replace("\n\nTOKEN", "\n\nimport os\nimport sys\n\nTOKEN")
    )

    after = checkout.units(checkout.index(), "src/app.py")

    assert [unit.key for unit in after] == [unit.key for unit in before]
    assert after[4].lines == (before[4].lines[0] + 3, before[4].lines[1] + 3)
    # The same text further down: the same fingerprint.
    assert after[4].fingerprint == before[4].fingerprint
    assert after[0].fingerprint != before[0].fingerprint


def test_text_comes_from_the_archive_and_no_file_of_the_repository_is_opened(
    indexed: Any, opened_files: list[object]
) -> None:
    """What is shown was hidden when it was indexed: the file may be gone, or changed."""
    checkout, state = indexed
    shutil.rmtree(checkout.root / "src")
    shutil.rmtree(checkout.root / "docs")

    with checkout.reader(state) as reader:
        opened_files.clear()
        shown = reader.text(reader.unit("main:src/app.py::TOKEN"))
        sections = reader.units("docs/guide.md")

    assert shown.text == f'TOKEN = "{PLACEHOLDER}"'
    assert len(sections) == 5
    assert not any(str(checkout.root) in str(path) for path in opened_files)
