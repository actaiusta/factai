"""A secret of every format is reserved whole, whatever is written before and after it."""

from collections.abc import Callable
from typing import Any

import pytest

from factai.packs import detect

SECRETS_OF_EACH_EXPRESSION = 5
CONTEXTS = {
    "between double quotes": '"{}"',
    "between single quotes": "'{}'",
    "alone on a line": "{}\n",
    "after a name that is not secret": "note = {}",
    "argument of a call": "connect({})",
    "item of a list": "[1, {}, 2]",
    "between brackets": "({})",
    "parameter of an address": "https://example.com/?key={}&page=2",
    "value in JSON": '{{"value": "{}"}}',
    "value in YAML": "value: {}\n",
    "followed by a comma": "{},",
    "followed by a dash": "{}-",
}


@pytest.mark.parametrize("context", CONTEXTS)
def test_secret_of_every_expression_is_reserved_whole_in_the_context(
    maker: Any, expressions: dict[str, Callable[[Any], tuple[str, str]]], context: str
) -> None:
    """A rule found a secret in one context and lost it in another: after a line `if`."""
    lost = []
    for name, written_by in expressions.items():
        for _ in range(SECRETS_OF_EACH_EXPRESSION):
            written, secret = written_by(maker)
            text = CONTEXTS[context].format(written)
            start = text.index(secret)
            if not any(
                found.start <= start and start + len(secret) <= found.end
                for found in detect(text)
            ):
                lost.append(name)

    assert len(expressions) == 21
    assert lost == []
