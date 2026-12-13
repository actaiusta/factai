"""Tests of the analysis of documents: each step once, and a failure only for its document."""

import json

import pytest

from factai.corpus import AnalysisFailed, FormatReason, Limits
from factai.corpus.analysis import tasks
from factai.corpus.analysis.documents import Detection, Subject, analyse
from factai.corpus.structure import as_plain_text, to_text

TOKEN = "ghp_" + "a1B2c3D4e5F6g7H8i9J0" + "k1L2m3N4o5P6q7R8"
PYTHON = f'''"""A module."""

TOKEN = "{TOKEN}"


class Session:
    def send(self, request):
        return request
'''
NOT_PYTHON = "def broken(:\n    pass\n"


def by_path(subjects: list[Subject], limits: Limits = Limits()) -> dict[str, object]:  # noqa: B008
    return {
        analysis.subject.path: analysis for analysis in analyse(subjects, limits, 2)
    }


def test_document_is_parsed_searched_and_hidden_and_each_result_is_new() -> None:
    (analysis,) = analyse([Subject("src/app.py", PYTHON, "python")], Limits(), 2)

    assert analysis.new_structure is not None
    assert analysis.new_detection is not None and analysis.new_detection.succeeded
    assert analysis.obscured is not None
    assert (analysis.obscured.format, analysis.obscured.reason) == ("python", None)
    assert TOKEN not in analysis.obscured.text + analysis.obscured.units
    assert "‹reserved: known token #1›" in analysis.obscured.text
    names = [unit[0] for unit in json.loads(analysis.obscured.units)["units"]]
    assert names == [None, "TOKEN", "Session", "Session.send"]


def test_what_was_computed_before_is_used_and_not_computed_again() -> None:
    """With the tree and the reserved stretches known, only the hiding is done."""
    first = by_path([Subject("src/app.py", PYTHON, "python")])["src/app.py"]
    known = Subject(
        "moved/app.py",
        PYTHON,
        "python",
        structure=first.new_structure,  # type: ignore[attr-defined]
        detection=first.new_detection,  # type: ignore[attr-defined]
    )

    (analysis,) = analyse([known], Limits(), 2)

    assert (analysis.new_structure, analysis.new_detection) == (None, None)
    assert analysis.obscured is not None
    assert analysis.obscured.text == first.obscured.text  # type: ignore[attr-defined]
    # The path is in the keys, and the keys are in the fingerprint.
    assert analysis.obscured.fingerprint != first.obscured.fingerprint  # type: ignore[attr-defined]


def test_text_not_written_in_its_format_is_read_as_plain_text_and_still_searched() -> (
    None
):
    text = NOT_PYTHON + f"# {TOKEN}\n"

    (analysis,) = analyse([Subject("broken.py", text, "python")], Limits(), 2)

    assert analysis.obscured is not None
    assert (analysis.obscured.format, analysis.obscured.reason) == (
        "text",
        "parse_error",
    )
    assert TOKEN not in analysis.obscured.text
    assert analysis.new_structure == to_text(
        as_plain_text(len(text), FormatReason.PARSE_ERROR)
    )


def test_plain_text_needs_no_format_and_its_tree_is_not_kept() -> None:
    (analysis,) = analyse([Subject("notes.txt", "some notes\n", "text")], Limits(), 2)

    assert analysis.new_structure is None
    assert analysis.obscured is not None
    assert (analysis.obscured.format, analysis.obscured.reason) == ("text", None)


def test_detection_that_does_not_end_leaves_its_document_not_readable_and_the_others_go_on() -> (
    None
):
    """A text of 1.9 MiB cannot be searched in a hundredth of a second."""
    large = "word " * 400_000
    subjects = [
        Subject("large.txt", large, "text"),
        Subject("src/app.py", PYTHON, "python", detection=Detection(True, ())),
    ]

    analyses = by_path(subjects, Limits(detection_s=0.01))

    stuck, fine = analyses["large.txt"], analyses["src/app.py"]
    assert stuck.obscured is None  # type: ignore[attr-defined]
    assert stuck.new_detection == Detection(succeeded=False)  # type: ignore[attr-defined]
    assert fine.obscured is not None  # type: ignore[attr-defined]


def test_format_that_does_not_end_leaves_its_document_as_plain_text() -> None:
    """A Markdown title of images opened and never closed takes the parser tens of seconds."""
    slow = "# " + "![" * 200_000 + "\n\nbody\n"

    (analysis,) = analyse(
        [Subject("slow.md", slow, "markdown")], Limits(format_s=0.5), 2
    )

    assert analysis.obscured is not None
    assert (analysis.obscured.format, analysis.obscured.reason) == ("text", "error")
    assert analysis.new_structure == to_text(
        as_plain_text(len(slow), FormatReason.ERROR)
    )


def test_kept_tree_that_cannot_be_read_back_leaves_its_document_as_plain_text() -> None:
    damaged = Subject(
        "a.py", PYTHON, "python", structure="{}", detection=Detection(True)
    )

    (analysis,) = analyse([damaged], Limits(), 1)

    assert analysis.obscured is not None
    assert (analysis.obscured.format, analysis.obscured.reason) == ("text", "error")
    assert analysis.new_structure == to_text(
        as_plain_text(len(PYTHON), FormatReason.ERROR)
    )


def test_document_that_cannot_be_hidden_even_as_plain_text_stops_the_analysis() -> None:
    """Nothing of a document is shown by guessing: 1.9 MiB are not hidden in a millisecond."""
    large = Subject("large.txt", "word " * 400_000, "text", detection=Detection(True))

    with pytest.raises(AnalysisFailed) as failed:
        list(analyse([large], Limits(format_s=0.001), 1))

    assert failed.value.path == "large.txt"


def test_two_units_with_one_name_make_the_document_plain_text(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The naming rules are built so that it cannot happen: here a format is made to fail."""
    real = tasks.named_units

    def same_names(*arguments: object) -> object:
        units = real(*arguments)  # type: ignore[arg-type]
        if len(units) == 1:
            return units
        return tuple(type(unit)("twice", unit.subtype, unit.span, 0) for unit in units)

    monkeypatch.setattr(tasks, "named_units", same_names)
    structure = tasks.parsed(PYTHON, "python")

    obscured = tasks.obscured(PYTHON, "src/app.py", structure, tasks.detected(PYTHON))

    assert (obscured.format, obscured.reason) == ("text", "duplicate_key")
    assert [unit[0] for unit in json.loads(obscured.units)["units"]] == [None]


def test_tree_a_format_gets_wrong_is_not_trusted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from factai.corpus import structure
    from factai.packs import Format, Kind, Node, Span

    def beyond_the_text(text: str) -> Node:
        return Node("module", Span(0, len(text) + 5))

    wrong = Format("wrong", 1, {"module": Kind.NAMESPACE}, beyond_the_text)
    monkeypatch.setitem(structure.FORMATS_BY_NAME, "wrong", wrong)

    kept = tasks.parsed("x = 1\n", "wrong")

    assert kept == to_text(as_plain_text(6, FormatReason.ERROR))
