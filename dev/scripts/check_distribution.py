"""Checks the two packages of a release before they are published.

Usage: python -I dev/scripts/check_distribution.py <folder with the built packages>

Exits 1, with one line per problem, when a package is missing, has another version
than pyproject.toml, lacks the license or the notice, or holds a file that is not
published.
"""

import sys
import tarfile
import tomllib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# Beside the code and its tests: the files every release carries, and the metadata.
SDIST_FILES = frozenset(
    {
        "CHANGELOG.md",
        "CONTRIBUTING.md",
        "SECURITY.md",
        "LICENSE",
        "NOTICE",
        "README.md",
        "pyproject.toml",
        "PKG-INFO",
        ".gitignore",
    }
)
SDIST_FOLDERS = ("src/factai/", "tests/")
# Whoever redistributes factai keeps them; the source files carry no license header.
LEGAL_FILES = ("LICENSE", "NOTICE")
# The tests of the tools for developers, and those that need the data of the
# evaluation: neither is published.
SDIST_NEVER = ("tests/dev/", "tests/evaluation/")


def project_version() -> str:
    """Return the version pyproject.toml declares."""
    with (ROOT / "pyproject.toml").open("rb") as file:
        return str(tomllib.load(file)["project"]["version"])


def sdist_problems(names: list[str], version: str) -> list[str]:
    """Return what the source package holds and should not: its files, by name."""
    top = f"factai-{version}/"
    problems = [
        f"source package: {legal} is missing"
        for legal in LEGAL_FILES
        if top + legal not in names
    ]
    for name in names:
        if not name.startswith(top):
            problems.append(f"source package: {name} is outside {top}")
            continue
        inner = name.removeprefix(top)
        if _compiled(inner):
            problems.append(f"source package: {inner} is compiled code")
        elif inner in SDIST_FILES:
            continue
        elif not inner.startswith(SDIST_FOLDERS) or inner.startswith(SDIST_NEVER):
            problems.append(f"source package: {inner} is not published")
    return problems


def wheel_problems(names: list[str], version: str) -> list[str]:
    """Return what the wheel holds and should not: its files, by name."""
    allowed = ("factai/", f"factai-{version}.dist-info/")
    licenses = f"factai-{version}.dist-info/licenses/"
    problems = [
        f"wheel: {legal} is missing"
        for legal in LEGAL_FILES
        if licenses + legal not in names
    ]
    for name in names:
        if _compiled(name):
            problems.append(f"wheel: {name} is compiled code")
        elif not name.startswith(allowed):
            problems.append(f"wheel: {name} is not published")
    return problems


def problems(folder: Path, version: str) -> list[str]:
    """Return every problem of the packages built in a folder."""
    sdist = folder / f"factai-{version}.tar.gz"
    wheel = folder / f"factai-{version}-py3-none-any.whl"
    expected = {sdist.name, wheel.name}
    # uv writes a .gitignore beside the packages it builds.
    found = {
        path.name
        for path in folder.iterdir()
        if path.is_file() and not path.name.startswith(".")
    }
    listed = [f"{name} is missing" for name in sorted(expected - found)]
    listed += [
        f"{name} is not a package of this version" for name in sorted(found - expected)
    ]
    if listed:
        return listed
    with tarfile.open(sdist) as archive:
        source = [member.name for member in archive.getmembers() if member.isfile()]
    with zipfile.ZipFile(wheel) as archive:
        built = [name for name in archive.namelist() if not name.endswith("/")]
    return sdist_problems(source, version) + wheel_problems(built, version)


def _compiled(name: str) -> bool:
    return name.endswith((".pyc", ".pyo")) or "__pycache__/" in name


def main(arguments: list[str]) -> int:
    if len(arguments) != 1:
        print(
            "usage: check_distribution.py <folder with the built packages>",
            file=sys.stderr,
        )
        return 2
    found = problems(Path(arguments[0]), project_version())
    for problem in found:
        print(problem, file=sys.stderr)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
