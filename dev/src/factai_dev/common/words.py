"""Counts in the lines a person reads."""


def counted(count: int, word: str) -> str:
    """Return the count with its word, plural when the count is not one."""
    return f"{count} {word}" if count == 1 else f"{count} {word}s"
