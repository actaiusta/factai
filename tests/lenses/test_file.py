"""Tests of the file of a lens: a header read as data, a body kept as it is written."""

import hashlib
from pathlib import Path

import pytest

from factai.lenses import LensError, LensProblem, read_lens

HEADER = (
    "format: 1\n"
    "name: review-notes\n"
    "version: 1.2.3\n"
    'description: "Looks for what the notes promise."\n'
    "input: question\n"
)
BODY = "Say what the text promises.\n"


def lens_file(header: str = HEADER, body: str = BODY) -> bytes:
    return f"---\n{header}---\n{body}".encode()


def problem_of(content: bytes) -> LensProblem:
    with pytest.raises(LensError) as refused:
        read_lens(content)
    return refused.value.problem


def test_body_that_looks_like_a_template_reaches_the_prompt_as_it_is_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, opened_files: list[object]
) -> None:
    """A template engine would open the file the body names and put its text in the prompt."""
    (tmp_path / "notes.txt").write_text("TEXT OF THE FILE")
    monkeypatch.chdir(tmp_path)
    body = (
        '{% include "notes.txt" %}\n'
        "{{ 7 * 7 }} {{ config }} ${HOME} %(name)s {0} {name}\n"
        "{# a comment #}\n"
    )
    read_lens(lens_file())  # whatever a first call loads is loaded here
    opened_files.clear()

    lens = read_lens(lens_file(body=body))

    assert lens.body == body
    assert opened_files == []


@pytest.mark.parametrize(
    "header",
    [
        HEADER.replace("review-notes", "!!python/object/apply:os.getcwd []"),
        HEADER.replace("1.2.3", "!!python/name:os.sep"),
        HEADER + "extra: !!python/object/new:os.system [true]\n",
    ],
)
def test_header_that_names_code_is_refused_and_nothing_runs(header: str) -> None:
    assert problem_of(lens_file(header)) is LensProblem.UNREADABLE_HEADER


def test_fingerprint_covers_the_header_in_its_canonical_form_and_the_body() -> None:
    """The canonical form is written here by hand: keys in order, no spaces."""
    canonical_header = (
        b'{"description":"Looks for what the notes promise.","format":1,'
        b'"input":"question","name":"review-notes","version":"1.2.3"}'
    )

    lens = read_lens(lens_file())

    assert (
        lens.fingerprint == hashlib.sha256(canonical_header + BODY.encode()).hexdigest()
    )


def test_fingerprint_follows_what_the_header_says_not_how_it_is_written() -> None:
    rewritten = (
        "# reordered, quoted another way\n"
        "input: 'question'\n"
        "description: Looks for what the notes promise.\n"
        "version: '1.2.3'\n"
        "name: review-notes\n"
        "format: 1\n"
    )

    assert (
        read_lens(lens_file(rewritten)).fingerprint
        == read_lens(lens_file()).fingerprint
    )


@pytest.mark.parametrize(
    "changed",
    [
        lens_file(body=BODY + "\n"),
        lens_file(body=BODY.rstrip("\n")),
        lens_file(body=BODY.replace("\n", "\r\n")),
        lens_file(HEADER.replace("1.2.3", "1.2.4")),
        lens_file(HEADER.replace("promise.", "promise")),
    ],
)
def test_any_change_of_header_or_body_changes_the_fingerprint(changed: bytes) -> None:
    assert read_lens(changed).fingerprint != read_lens(lens_file()).fingerprint


def test_body_starts_after_the_first_line_that_closes_the_header() -> None:
    body = "First part.\n---\nname: not-a-header\n---\nLast part, no line end"

    assert read_lens(lens_file(body=body)).body == body


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("format", "2"),
        ("format", '"1"'),
        ("format", "true"),
        ("format", "1.0"),
        ("name", "Review"),
        ("name", "r"),
        ("name", "9lives"),
        ("name", "under_score"),
        ("name", "a" * 41),
        ("version", "1.2"),
        ("version", "1.0"),
        ("version", "01.2.3"),
        ("version", "1.2.3-beta"),
        ("description", '"' + "d" * 301 + '"'),
        ("description", "[a, list]"),
        ("input", "perimeter"),
        ("input", "~"),
    ],
)
def test_value_a_key_does_not_admit_is_refused_naming_the_key(
    key: str, value: str
) -> None:
    lines = [
        f"{key}: {value}\n" if line.startswith(f"{key}:") else line
        for line in HEADER.splitlines(keepends=True)
    ]

    with pytest.raises(LensError) as refused:
        read_lens(lens_file("".join(lines)))

    assert refused.value.problem is LensProblem.WRONG_HEADER
    assert refused.value.key == key


@pytest.mark.parametrize("key", ["format", "name", "version", "description", "input"])
def test_missing_key_is_refused_naming_the_key(key: str) -> None:
    lines = [line for line in HEADER.splitlines(keepends=True) if key not in line]

    with pytest.raises(LensError) as refused:
        read_lens(lens_file("".join(lines)))

    assert refused.value.problem is LensProblem.WRONG_HEADER
    assert refused.value.key == key


def test_key_the_format_does_not_know_is_refused_without_repeating_it() -> None:
    """The name of an unknown key is text of the file, and an error carries none."""
    with pytest.raises(LensError) as refused:
        read_lens(lens_file(HEADER + "scope_marker_7f3a: any\n"))

    assert refused.value.problem is LensProblem.WRONG_HEADER
    assert refused.value.key is None
    assert "scope_marker_7f3a" not in repr(refused.value)


@pytest.mark.parametrize(
    ("content", "problem"),
    [
        (BODY.encode(), LensProblem.NO_HEADER),
        (b"\n" + lens_file(), LensProblem.NO_HEADER),
        (b"\xef\xbb\xbf" + lens_file(), LensProblem.NO_HEADER),
        (lens_file().replace(b"\n", b"\r\n"), LensProblem.NO_HEADER),
        (f"---\n{HEADER}".encode(), LensProblem.NO_HEADER),
        (f"---\n{HEADER}--- \n{BODY}".encode(), LensProblem.NO_HEADER),
        (lens_file(body=""), LensProblem.EMPTY_BODY),
        (f"---\n{HEADER}---".encode(), LensProblem.EMPTY_BODY),
        (lens_file("- a list\n"), LensProblem.UNREADABLE_HEADER),
        (lens_file("format: [1\n"), LensProblem.UNREADABLE_HEADER),
        (lens_file(""), LensProblem.UNREADABLE_HEADER),
        (lens_file(body="caf\xe9").replace(b"\xc3\xa9", b"\xe9"), LensProblem.NOT_UTF8),
    ],
)
def test_file_that_is_not_a_header_and_a_body_is_refused(
    content: bytes, problem: LensProblem
) -> None:
    assert problem_of(content) is problem


def test_error_about_a_lens_carries_none_of_its_text() -> None:
    marker = "MARKER-4c1e"
    refusals = []
    for content in (
        lens_file(HEADER.replace("review-notes", marker)),
        lens_file(HEADER.replace("1.2.3", f"[{marker}")),
        lens_file(HEADER + f"{marker}: 1\n"),
        f"{marker}\n".encode(),
    ):
        with pytest.raises(LensError) as refused:
            read_lens(content)
        refusals.append(refused.value)

    for refusal in refusals:
        assert marker not in f"{refusal!r} {refusal} {refusal.__cause__!r}"
        assert refusal.__context__ is None or refusal.__suppress_context__
