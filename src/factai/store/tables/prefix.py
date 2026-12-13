"""The names of the archive that start with what a person wrote."""

# Greater than any text that goes on with characters of the names factai gives.
_PAST_EVERY_NAME = "\U0010ffff"


def bounds(prefix: str) -> tuple[str, str]:
    """Return the range of the names starting with a prefix, for a comparison in SQL.

    A comparison, not LIKE: no character of the prefix is read as a pattern.
    """
    return prefix, prefix + _PAST_EVERY_NAME
