"""Names that say their value is a secret."""

import re
from itertools import pairwise

_LOWER_THEN_UPPER = re.compile(r"([a-z])([A-Z])")
_SEPARATORS = re.compile(r"[_.-]")
_WORDS = frozenset(
    {
        "password",
        "passwd",
        "pwd",
        "secret",
        "token",
        "apikey",
        "credential",
        "credentials",
        "passphrase",
        "hmac",
    }
)
_ENDINGS = ("password", "passwd", "secret", "token")
_PAIRS = frozenset(
    {
        ("api", "key"),
        ("access", "key"),
        ("private", "key"),
        ("client", "secret"),
        ("secret", "key"),
    }
)


def is_secret_name(name: str) -> bool:
    """Tell whether the words of a name, as in `apiKey` or `PG_PASSWORD`, name a secret."""
    words = [
        word.lower()
        for word in _SEPARATORS.split(_LOWER_THEN_UPPER.sub(r"\1_\2", name))
        if word
    ]
    return any(
        word in _WORDS or word.endswith(_ENDINGS) for word in words
    ) or not _PAIRS.isdisjoint(pairwise(words))
