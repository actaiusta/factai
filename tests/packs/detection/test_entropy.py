"""Tests of the long strings whose characters look drawn at random."""

import pytest

from factai.packs import CandidateKind, detect

NBSP = "\u00a0"
# 36 different characters: more than 5 bits each.
RANDOM = "q7Rk2ZpL9xVbN4mT8sWc1YhJ6dGf3KaE5uPo"
OTHER = "Zt5Hq1LwX8nB3vKc7RmJ2pY9sDg4FaU6eNo"
# 16 characters written once and 8 written twice: exactly 4.5 bits each.
AT_THE_THRESHOLD = "AcEgIkMoQsUwY135" + "bDfHjLnP" * 2


def reserved(text: str) -> list[tuple[CandidateKind, str]]:
    return [(found.kind, text[found.start : found.end]) for found in detect(text)]


def random(sequence: str) -> list[tuple[CandidateKind, str]]:
    return [(CandidateKind.HIGH_ENTROPY, sequence)]


@pytest.mark.parametrize(
    "text",
    [
        "signature {} of the build\n",
        "sig: {}\n",
        "[{}]\n",
        "令{}令\n",
        "path C:\\keys\\{}.bin\n",
    ],
)
def test_long_random_string_is_reserved_wherever_it_is_written(text: str) -> None:
    assert reserved(text.format(RANDOM)) == random(RANDOM)


def test_string_is_taken_as_long_as_its_characters_go_on() -> None:
    whole = f"{RANDOM}+/=_-{OTHER}"

    assert reserved(f"value: ({whole})\n") == random(whole)


def test_strings_joined_by_a_comma_are_reserved_one_by_one() -> None:
    assert reserved(f"{RANDOM},{OTHER}\n") == random(RANDOM) + random(OTHER)


@pytest.mark.parametrize(
    "sequence",
    [
        RANDOM[:19],
        RANDOM.lower(),
        RANDOM.upper(),
        "".join(letter for letter in RANDOM + OTHER if not letter.isdigit()),
        "aB3" * 12,
        "0123456789abcdefABCDEF" * 2,
        "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/",
        RANDOM + "QRSTUVWXYZ",
        RANDOM + "klmnopqrst",
        RANDOM[:8] + "0123456789" + RANDOM[20:],
    ],
)
def test_string_that_is_short_regular_or_an_alphabet_stays_in_view(
    sequence: str,
) -> None:
    assert reserved(f"value {sequence} here\n") == []


@pytest.mark.parametrize(
    "text",
    [
        "https://cdn.example/assets/{}.js",
        "see ftp://files.example/{}",
        "/static/build/{}",
        "/{}",
        "src=https://cdn.example/a.js?v={}",
    ],
)
def test_string_in_an_address_or_in_a_path_stays_in_view(text: str) -> None:
    assert reserved(text.format(RANDOM) + "\n") == []


@pytest.mark.parametrize("space", [" ", NBSP, "\u3000", "\u2028", "\x1f"])
def test_string_after_an_address_and_any_space_is_reserved(space: str) -> None:
    """Read with the ASCII spaces alone, the string would be part of the address."""
    assert reserved(f"https://example.com/{space}{RANDOM}\n") == random(RANDOM)


@pytest.mark.parametrize(
    "kind",
    ["CERTIFICATE", "CERTIFICATE REQUEST", "PUBLIC KEY", "PGP PUBLIC KEY BLOCK"],
)
def test_string_in_a_certificate_or_in_a_public_key_stays_in_view(kind: str) -> None:
    block = f"-----BEGIN {kind}-----\n{RANDOM}\n{OTHER}\n-----END {kind}-----\n"

    assert reserved(f"{block}{RANDOM}\n") == random(RANDOM)


@pytest.mark.parametrize(
    "text",
    [
        "-----BEGIN CERTIFICATE-----\n{}\n",
        "-----BEGIN CERTIFICATE-----\n{}\n-----END PUBLIC KEY-----\n",
        "-----END CERTIFICATE-----\n{}\n-----BEGIN CERTIFICATE-----\n",
        (
            "-----BEGIN CERTIFICATE-----\n{}\n"
            "-----BEGIN CERTIFICATE-----\nMIIDdzCC\n-----END CERTIFICATE-----\n"
        ),
    ],
)
def test_string_after_a_certificate_line_that_is_never_closed_is_reserved(
    text: str,
) -> None:
    """A first line alone must not put the rest of a file in view."""
    assert reserved(text.format(RANDOM)) == random(RANDOM)


def test_string_with_exactly_the_least_entropy_is_reserved() -> None:
    """The rounding of a machine must not decide: whole numbers do, at the threshold."""
    tripled = "".join(letter * 3 for letter in AT_THE_THRESHOLD)
    scattered = "".join(tripled[start::3] for start in range(3))

    assert reserved(f"a {AT_THE_THRESHOLD} b {scattered} c\n") == random(
        AT_THE_THRESHOLD
    ) + random(scattered)


def test_string_just_under_the_least_entropy_stays_in_view() -> None:
    under = AT_THE_THRESHOLD.replace("5", "b")

    assert reserved(f"a {under} b\n") == []
