"""The size of a text in tokens, as factai estimates it: the same on every machine."""

_CHARACTERS_PER_TOKEN = 4


def tokens(text: str) -> int:
    """Return the estimated size of a text: its characters divided by 4, rounded up."""
    return tokens_of(len(text))


def tokens_of(characters: int) -> int:
    """Return the estimated size of a text of this many characters."""
    return -(-characters // _CHARACTERS_PER_TOKEN)
