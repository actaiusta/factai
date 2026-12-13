"""The checks a release passes before publication: its packages and its notes."""

import importlib.util
import io
import tarfile
import zipfile
from pathlib import Path
from types import ModuleType

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "dev" / "scripts"
VERSION = "0.1.0"
SDIST = [
    "factai-0.1.0/PKG-INFO",
    "factai-0.1.0/pyproject.toml",
    "factai-0.1.0/LICENSE",
    "factai-0.1.0/NOTICE",
    "factai-0.1.0/src/factai/__init__.py",
    "factai-0.1.0/tests/conftest.py",
]
WHEEL = [
    "factai/__init__.py",
    "factai-0.1.0.dist-info/METADATA",
    "factai-0.1.0.dist-info/licenses/LICENSE",
    "factai-0.1.0.dist-info/licenses/NOTICE",
]
CHANGELOG = """# Changelog

## 0.2.0 (unreleased)

### Summary

none

## 0.1.0 (2026-12-15)

### Summary

First preview.

## 0.0.1 (2026-11-01)

Older.
"""


def script(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def built(folder: Path, sdist: list[str], wheel: list[str]) -> Path:
    """Write the two packages of version 0.1.0, holding files with these names."""
    with tarfile.open(folder / "factai-0.1.0.tar.gz", "w:gz") as archive:
        for name in sdist:
            member = tarfile.TarInfo(name)
            archive.addfile(member, io.BytesIO(b""))
    with zipfile.ZipFile(folder / "factai-0.1.0-py3-none-any.whl", "w") as archive:
        for name in wheel:
            archive.writestr(name, "")
    return folder


def test_packages_with_only_what_is_published_pass(tmp_path: Path) -> None:
    check = script("check_distribution")
    # As uv writes it beside the packages.
    (tmp_path / ".gitignore").write_text("*\n")

    assert check.problems(built(tmp_path, SDIST, WHEEL), VERSION) == []


@pytest.mark.parametrize(
    ("sdist", "wheel", "problem"),
    [
        (
            [name for name in SDIST if not name.endswith("/NOTICE")],
            WHEEL,
            "source package: NOTICE is missing",
        ),
        (
            [name for name in SDIST if not name.endswith("/LICENSE")],
            WHEEL,
            "source package: LICENSE is missing",
        ),
        (
            SDIST,
            [name for name in WHEEL if not name.endswith("/NOTICE")],
            "wheel: NOTICE is missing",
        ),
    ],
)
def test_a_package_without_the_license_or_the_notice_is_a_problem(
    tmp_path: Path, sdist: list[str], wheel: list[str], problem: str
) -> None:
    check = script("check_distribution")

    found = check.problems(built(tmp_path, sdist, wheel), VERSION)

    assert found == [problem]


@pytest.mark.parametrize(
    ("sdist", "wheel", "problem"),
    [
        (
            [*SDIST, "factai-0.1.0/dev/pyproject.toml"],
            WHEEL,
            "dev/pyproject.toml is not published",
        ),
        (
            [*SDIST, "factai-0.1.0/tests/dev/test_replay.py"],
            WHEEL,
            "tests/dev/test_replay.py",
        ),
        (
            [*SDIST, "factai-0.1.0/eval/corpora/build.py"],
            WHEEL,
            "eval/corpora/build.py",
        ),
        (
            [*SDIST, "factai-0.1.0/src/factai/__pycache__/a.cpython-313.pyc"],
            WHEEL,
            "compiled",
        ),
        (
            SDIST,
            [*WHEEL, "factai_dev/__init__.py"],
            "factai_dev/__init__.py is not published",
        ),
        (SDIST, [*WHEEL, "factai/store.pyc"], "compiled"),
        ([*SDIST, "elsewhere/x"], WHEEL, "outside factai-0.1.0/"),
    ],
)
def test_a_file_that_is_not_published_is_a_problem(
    tmp_path: Path, sdist: list[str], wheel: list[str], problem: str
) -> None:
    check = script("check_distribution")

    found = check.problems(built(tmp_path, sdist, wheel), VERSION)

    assert len(found) == 1
    assert problem in found[0]


def test_packages_of_another_version_are_a_problem(tmp_path: Path) -> None:
    check = script("check_distribution")

    found = check.problems(built(tmp_path, SDIST, WHEEL), "0.1.1")

    assert found == [
        "factai-0.1.1-py3-none-any.whl is missing",
        "factai-0.1.1.tar.gz is missing",
        "factai-0.1.0-py3-none-any.whl is not a package of this version",
        "factai-0.1.0.tar.gz is not a package of this version",
    ]


def test_notes_are_the_section_of_the_version() -> None:
    notes = script("release_notes")

    assert notes.section(CHANGELOG, "0.1.0") == "### Summary\n\nFirst preview.\n"


@pytest.mark.parametrize("version", ["0.2.0", "0.3.0", "0.1"])
def test_no_notes_for_a_version_unreleased_or_absent(version: str) -> None:
    notes = script("release_notes")

    assert notes.section(CHANGELOG, version) is None
