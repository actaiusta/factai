"""Tests of the time of the detection on texts built to make a search slow."""

import time

import pytest

from factai.packs import detect

RANDOM = "q7Rk2ZpL9xVbN4mT8sWc1YhJ6dGf3KaE5uPo"
NBSP = "\u00a0"
KIB = 1024
SECONDS = 2.0
# The target of the largest document, 2 seconds, fails only when passed by a fifth.
LARGEST_DOCUMENT_SECONDS = 2.0 * 1.2

# Each piece is repeated up to the size of the text.
PIECES = {
    "only equals signs": "=",
    "lines of one equals sign": "=\n",
    "lines of three equals signs": "===\n",
    "delimiters with invisible characters": "=\u200b=\u200b= END R1\n",
    "random strings joined by commas": RANDOM + ",",
    "random strings joined by spaces that are not ASCII": RANDOM + NBSP,
    "random strings at the threshold": "AcEgIkMoQsUwY135bDfHjLnPbDfHjLnP,",
    "one random string at the threshold": "AcEgIkMoQsUwY135bDfHjLnPbDfHjLnP",
    "one random string": RANDOM,
    "only letters": "a",
    "names that are never assigned": "password ",
    "names with a type that never ends": "password: a, a, a, a, a, a,",
    "opened double quotes": 'password="',
    "opened quotes of both kinds": "password='token=\"",
    "values that are discarded": 'name = "some value here" ',
    "lines with a short value": "password=abc\n",
    "lines with a value that is code": "password = a + b\n",
    "lines of one letter": "a\n",
    "schemes without an address": "a://",
    "addresses without a host": "a://b:c",
    "addresses with a colon after another": "a://b:" + "c:" * 20,
    "first lines of certificates": "-----BEGIN CERTIFICATE-----\n",
    "last lines of keys": "-----END PRIVATE KEY",
    "first lines of keys": "-----BEGIN PRIVATE KEY-----\n",
    "words that open a key": "-----BEGIN A A A A A A A A ",
    "netrc entries without a password": "machine a login b ",
    "basic without credentials": "basic basic ",
    "authorization without a value": "authorization: '",
    "bearer without a credential": "bearer bearer ",
    "bearer with words of letters": "Bearer abcdefghij ",
    "authorization with a scheme and no credential": "authorization: token ",
    "authorization with schemes that never end": "authorization: " + "a" * 30,
    "opened escaped quotes": 'password=\\"',
    "escaped values that never close": '\\"password\\": \\"' + RANDOM,
    "authorization with escaped quotes that never close": '\\"Authorization\\": \\"',
    "backslashes": "\\",
    "token prefixes": "ghp_ sk- xoxb- eyJ.eyJ. glpat- ",
    "long words": "a" * 25 + " ",
}


def text_of(piece: str, size: int) -> str:
    return piece * (size // len(piece.encode()) + 1)


@pytest.mark.parametrize("built_from", PIECES)
def test_time_does_not_grow_with_the_square_of_the_text(built_from: str) -> None:
    """An expression tried from every position took 4 seconds on 8 KiB of letters."""
    text = text_of(PIECES[built_from], 256 * KIB)

    started = time.perf_counter()
    detect(text)

    assert time.perf_counter() - started < SECONDS


@pytest.mark.performance
@pytest.mark.parametrize("built_from", PIECES)
def test_largest_document_takes_at_most_two_seconds(built_from: str) -> None:
    text = text_of(PIECES[built_from], 2048 * KIB)

    started = time.perf_counter()
    detect(text)

    assert time.perf_counter() - started <= LARGEST_DOCUMENT_SECONDS
