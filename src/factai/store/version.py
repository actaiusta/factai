"""The version of what the archive holds, kept in a file read before the database."""

import re
from dataclasses import dataclass

FILE_NAME = "VERSION"
SCHEMA = 1
# The oldest version of factai that reads this schema: an older one says which it needs.
READABLE_SINCE = "0.1.0"
# The version of the algorithms behind every identifier and fingerprint in the archive.
IDENTIFIERS = 1

_SCHEMA_LINE = re.compile(r"[1-9][0-9]{0,8}")
_RELEASE_LINE = re.compile(r"[0-9]+(\.[0-9a-z]+){1,4}")


@dataclass(frozen=True, slots=True)
class SchemaVersion:
    schema: int
    readable_since: str | None


def current() -> bytes:
    """Return the content of the version file for the schema this version writes."""
    return f"{SCHEMA}\n{READABLE_SINCE}\n".encode("ascii")


def parse(content: bytes) -> SchemaVersion | None:
    """Read a version file, of this or of a later version; None if it has no schema number."""
    try:
        lines = content.decode("ascii").split("\n")
    except UnicodeDecodeError:
        return None
    if not _SCHEMA_LINE.fullmatch(lines[0]):
        return None
    # The second line ends in a message: anything but a release number is left out.
    release = lines[1] if len(lines) > 1 and _RELEASE_LINE.fullmatch(lines[1]) else None
    return SchemaVersion(int(lines[0]), release)
