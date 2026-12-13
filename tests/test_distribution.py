"""Checks on the distribution metadata and on the files every release carries."""

import re
import unicodedata
from importlib import metadata
from pathlib import Path

import pytest

REPOSITORY_ROOT = Path(__file__).resolve().parent.parent

ADMITTED_RUNTIME_DEPENDENCIES = frozenset(
    {"pydantic", "typer", "rich", "pyyaml", "zstandard", "markdown-it-py", "rfc8785"}
)
ADMITTED_EXTRAS = frozenset({"anthropic", "openai", "gemini"})
# The tools for developers are a package of their own, never published with factai.
PROGRAMS = frozenset({"factai"})
REQUIRED_REPOSITORY_FILES = (
    "LICENSE",
    "NOTICE",
    "README.md",
    "SECURITY.md",
    "CONTRIBUTING.md",
    "CODE_OF_CONDUCT.md",
    "CHANGELOG.md",
    ".github/ISSUE_TEMPLATE/config.yml",
    ".github/ISSUE_TEMPLATE/bug.yml",
    ".github/ISSUE_TEMPLATE/feature.yml",
    ".github/ISSUE_TEMPLATE/question.yml",
    ".github/pull_request_template.md",
)
SOURCE_FOLDERS = ("src", "tests")
PROJECT_ADDRESS = "https://github.com/actaiusta/factai"
# The systems and the versions of Python the pipeline tests, and nothing else.
SUPPORTED_CLASSIFIERS = frozenset(
    {
        "Operating System :: POSIX :: Linux",
        "Operating System :: MacOS",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
        "Programming Language :: Python :: 3.13",
    }
)

LICENSE_HEADER_WORDS = re.compile(r"licen[cs]e|copyright|spdx", re.IGNORECASE)


def _requirement_name(requirement: str) -> str:
    name = re.match(r"[A-Za-z0-9][A-Za-z0-9._-]*", requirement)
    assert name is not None, requirement
    return re.sub(r"[-_.]+", "-", name.group()).lower()


def _leading_comment_lines(source: str) -> list[str]:
    lines = []
    for line in source.splitlines():
        if line.strip() and not line.lstrip().startswith("#"):
            break
        lines.append(line)
    return lines


def test_distribution_declares_name_license_and_minimum_python() -> None:
    declared = metadata.metadata("factai")

    assert declared["Name"] == "factai"
    assert declared["License-Expression"] == "Apache-2.0"
    assert declared["Requires-Python"] == ">=3.11"


def test_distribution_summary_is_the_motto_of_the_readme() -> None:
    readme = (REPOSITORY_ROOT / "README.md").read_text(encoding="utf-8")

    assert f"<strong>{metadata.metadata('factai')['Summary']}</strong>" in readme


def test_distribution_carries_the_license_and_the_notice() -> None:
    declared = metadata.metadata("factai")

    assert declared.get_all("License-File") == ["LICENSE", "NOTICE"]


def test_distribution_names_its_author_and_where_the_project_lives() -> None:
    declared = metadata.metadata("factai")

    assert declared["Author"] == "Mirko Renzelli"
    assert declared.get_all("Project-URL") == [
        f"Homepage, {PROJECT_ADDRESS}",
        f"Source, {PROJECT_ADDRESS}",
        f"Issues, {PROJECT_ADDRESS}/issues",
    ]


def test_distribution_is_a_preview_for_the_supported_platforms_only() -> None:
    classifiers = set(metadata.metadata("factai").get_all("Classifier") or [])

    assert "Development Status :: 3 - Alpha" in classifiers
    platforms = ("Operating System ::", "Programming Language :: Python :: 3.")
    assert {
        classifier for classifier in classifiers if classifier.startswith(platforms)
    } == SUPPORTED_CLASSIFIERS


def test_runtime_dependencies_are_only_the_admitted_ones() -> None:
    requirements = metadata.requires("factai") or []
    always_installed = {
        _requirement_name(requirement)
        for requirement in requirements
        if "extra ==" not in requirement
    }

    assert always_installed <= ADMITTED_RUNTIME_DEPENDENCIES


def test_extras_are_only_the_admitted_ones() -> None:
    extras = set(metadata.metadata("factai").get_all("Provides-Extra") or [])

    assert extras <= ADMITTED_EXTRAS


def test_factai_installs_its_own_program_only() -> None:
    programs = {
        entry.name
        for entry in metadata.distribution("factai").entry_points
        if entry.group == "console_scripts"
    }

    assert programs == PROGRAMS


@pytest.mark.parametrize("file_name", REQUIRED_REPOSITORY_FILES)
def test_repository_carries_required_file(file_name: str) -> None:
    assert (REPOSITORY_ROOT / file_name).is_file()


@pytest.mark.parametrize("file_name", REQUIRED_REPOSITORY_FILES)
def test_repository_file_holds_no_placeholder(file_name: str) -> None:
    text = (REPOSITORY_ROOT / file_name).read_text(encoding="utf-8")

    assert "REPLACE-WITH" not in text


def test_no_source_file_starts_with_a_license_header() -> None:
    source_files = [
        path
        for folder in SOURCE_FOLDERS
        for path in sorted((REPOSITORY_ROOT / folder).rglob("*.py"))
    ]
    assert source_files

    with_header = [
        str(path.relative_to(REPOSITORY_ROOT))
        for path in source_files
        if any(
            LICENSE_HEADER_WORDS.search(line)
            for line in _leading_comment_lines(path.read_text(encoding="utf-8"))
        )
    ]

    assert with_header == []


def test_no_python_file_holds_a_character_a_reader_cannot_see() -> None:
    """An invisible character changes what a line does without changing how it reads.

    Such characters are written with their escape, as in "\\u00a0".
    """
    hidden = {
        f"{path.relative_to(REPOSITORY_ROOT)}:{number}: U+{ord(character):04X}"
        for folder in ("src", "tests")
        for path in sorted((REPOSITORY_ROOT / folder).rglob("*.py"))
        for number, line in enumerate(path.read_text().split("\n"), 1)
        for character in line
        if character != " " and unicodedata.category(character)[0] in "CZ"
    }

    assert hidden == set()


# What only the project documents use: a section sign, a document name, an entry of the
# register of changes, a security scenario, a folder of the documents. The patterns are
# written so that this file does not match them.
INTERNAL_REFERENCES = re.compile(
    r"\u00a7"
    r"|REPORT-[A-Za-z]"
    r"|\bC-[0-9]{3}\b"
    r"|\bSA[0-9]{1,2}\b"
    r"|\bdocumental[e]\b"
    r"|\bstagin[g]/"
    r"|\bstud[i]/"
    r"|\bcambiamenti\.md\b"
    r"|\bversionamento\.md\b"
    r"|\bmapping-do[c]\b"
)
# Every text the code repository publishes or runs: the evaluation corpora are data.
INTERNAL_REFERENCE_FOLDERS = ("src", "tests", "dev", ".github")
INTERNAL_REFERENCE_SUFFIXES = frozenset(
    {".py", ".toml", ".yml", ".yaml", ".md", ".txt", ".json"}
)


def test_nothing_names_the_project_documents() -> None:
    files = [
        path
        for folder in INTERNAL_REFERENCE_FOLDERS
        for path in sorted((REPOSITORY_ROOT / folder).rglob("*"))
        if path.is_file()
        and path.suffix in INTERNAL_REFERENCE_SUFFIXES
        and "__pycache__" not in path.parts
    ] + [
        REPOSITORY_ROOT / name
        for name in (*REQUIRED_REPOSITORY_FILES, "pyproject.toml", "Makefile")
    ]

    found = [
        f"{path.relative_to(REPOSITORY_ROOT)}:{number}: {match.group()}"
        for path in files
        if path.is_file()
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        for match in INTERNAL_REFERENCES.finditer(line)
    ]

    assert found == []


@pytest.mark.parametrize(
    "line",
    [
        "# See \u00a74.2.",
        "# As " + "REPORT" + "-lettura says.",
        "# Fixes " + "C" + "-092.",
        "# Defends against " + "SA" + "20.",
        "# Written in the " + "documen" + "tale" + ".",
        "# The rule is in " + "staging" + "/ now.",
        "# Measured in " + "studi" + "/ last week.",
        "# Listed in " + "cambiamenti" + ".md.",
    ],
)
def test_an_internal_reference_is_found(line: str) -> None:
    assert INTERNAL_REFERENCES.search(line)


@pytest.mark.parametrize(
    "line",
    [
        "R1 · src/app.py",
        "A-3c1a.4",
        "F-abfe#2",
        "the staging area of git",
        "SAX parser",
    ],
)
def test_what_factai_itself_writes_is_not_an_internal_reference(line: str) -> None:
    assert not INTERNAL_REFERENCES.search(line)
