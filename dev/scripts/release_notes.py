"""Prints the section of CHANGELOG.md of a version: the text of its release on GitHub.

Usage: python -I dev/scripts/release_notes.py <version>

Exits 1 when the section is missing or still says the version is unreleased.
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def section(changelog: str, version: str) -> str | None:
    """Return the text under the heading of a released version, or None."""
    lines = changelog.splitlines()
    heading = re.compile(rf"## {re.escape(version)}(?: \((?P<when>[^)]*)\))?")
    start = next((n for n, line in enumerate(lines) if heading.fullmatch(line)), None)
    if start is None:
        return None
    found = heading.fullmatch(lines[start])
    if found is not None and found.group("when") == "unreleased":
        return None
    end = next(
        (n for n in range(start + 1, len(lines)) if lines[n].startswith("## ")),
        len(lines),
    )
    return "\n".join(lines[start + 1 : end]).strip() + "\n"


def main(arguments: list[str]) -> int:
    if len(arguments) != 1:
        print("usage: release_notes.py <version>", file=sys.stderr)
        return 2
    (version,) = arguments
    text = section((ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), version)
    if text is None:
        print(
            f"CHANGELOG.md has no released section for {version}: "
            f'write "## {version} (<date>)" with its parts',
            file=sys.stderr,
        )
        return 1
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
