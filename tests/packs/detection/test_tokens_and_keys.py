"""Tests of the secrets recognised by their form: private keys and tokens of known issuers."""

import pytest

from factai.packs import CandidateKind, detect

# Built from pieces: no line of this file holds a string with the form of a token.
TOKENS = {
    "AWS access key": "AKIA" + "ABCD2345" * 2,
    "GitHub personal": "ghp_" + "a1B2" * 9,
    "GitHub OAuth": "gho_" + "a1B2" * 9,
    "GitHub user to server": "ghu_" + "a1B2" * 9,
    "GitHub server to server": "ghs_" + "a1B2" * 9,
    "GitHub refresh": "ghr_" + "a1B2" * 9,
    "Slack": "xoxb-" + "12345-abcde",
    "Google API key": "AIza" + "a1B2-_c3" * 4 + "abc",
    "Stripe live": "sk_live_" + "a1B2" * 4,
    "Anthropic": "sk-ant-" + "a1B2" * 5,
    "OpenAI": "sk-" + "a1B2" * 5,
    "JWT": "eyJ" + "a1B2c" + ".eyJ" + "d3E4f" + "." + "g5H6i",
    "GitLab personal": "glpat-" + "a1B2" * 5,
    "GitLab feature flags": "glffct-" + "a1B2" * 5,
    "Hugging Face": "hf_" + "aBcD" * 8 + "ef",
    "Databricks": "dapi" + "0a1b" * 8,
    "DigitalOcean": "dop_v1_" + "0a1b" * 16,
    "Shopify": "shpat_" + "0a1B" * 8,
    "SendGrid": "SG." + "a1B2-_c3" * 2 + "abcdef" + "." + "a1B2-_c3" * 5 + "abc",
    "Twilio": "SK" + "0a1B" * 8,
    "age secret key": "AGE-SECRET-KEY-1" + "QPZRY9X8" * 7 + "GF",
}
# Letters and digits that are not ASCII; the last one entered Unicode in version 15.
NOT_ASCII = ["令", "é", "٣", "\U00031350"]
KEY = "-----BEGIN RSA PRIVATE KEY-----\nMIIEpAIBAAKCAQEA\n-----END RSA PRIVATE KEY-----"


def reserved(text: str) -> list[tuple[CandidateKind, str]]:
    return [(found.kind, text[found.start : found.end]) for found in detect(text)]


@pytest.mark.parametrize("issuer", TOKENS)
def test_token_of_a_known_issuer_is_reserved_whole_and_alone(issuer: str) -> None:
    token = TOKENS[issuer]

    assert reserved(f"The key is {token}, rotate it.\n") == [
        (CandidateKind.KNOWN_TOKEN, token)
    ]


@pytest.mark.parametrize("issuer", TOKENS)
@pytest.mark.parametrize("neighbour", NOT_ASCII)
def test_token_next_to_a_letter_that_is_not_ascii_is_reserved(
    issuer: str, neighbour: str
) -> None:
    """A text in Chinese writes a token with no space around it.

    With the letters of the interpreter the answer would also change with its
    version: the last neighbour is a letter only for Python 3.12 and later.
    """
    token = TOKENS[issuer]

    assert reserved(f"{neighbour}{token}{neighbour}") == [
        (CandidateKind.KNOWN_TOKEN, token)
    ]


@pytest.mark.parametrize(
    "text",
    [
        "ghp_" + "a1B2" * 8 + "a1B",
        "AKIA" + "ABCD2345" + "ABCD234",
        "dapi" + "0a1b" * 7 + "0a1",
        "hf_" + "aBcD" * 8 + "e",
        "SK" + "0a1B" * 8 + "0",
        "task-" + "a1B2" * 5,
        "xghp_" + "a1B2" * 9,
    ],
)
def test_text_that_only_resembles_a_token_stays_in_view(text: str) -> None:
    assert reserved(f"See {text} in the log.\n") == []


@pytest.mark.parametrize(
    "header",
    [
        "RSA PRIVATE KEY",
        "PRIVATE KEY",
        "EC PRIVATE KEY",
        "OPENSSH PRIVATE KEY",
        "ENCRYPTED PRIVATE KEY",
        "PGP PRIVATE KEY BLOCK",
    ],
)
def test_private_key_is_reserved_from_its_first_line_to_its_last(header: str) -> None:
    key = f"-----BEGIN {header}-----\nMIIEpAIBAAKCAQEA\nq8Xw\n-----END {header}-----"

    assert reserved(f"key:\n{key}\nnext line\n") == [(CandidateKind.PRIVATE_KEY, key)]


def test_private_key_without_its_last_line_is_reserved_to_the_end_of_the_text() -> None:
    """A key cut by a careless copy is still a key."""
    cut = "-----BEGIN PRIVATE KEY-----\nMIIEpAIBAAKCAQEA\nand the text goes on\n"

    assert reserved("key:\n" + cut) == [(CandidateKind.PRIVATE_KEY, cut)]


def test_each_private_key_ends_at_its_own_last_line() -> None:
    text = f"{KEY}\nbetween the two\n{KEY}\n"

    assert reserved(text) == [
        (CandidateKind.PRIVATE_KEY, KEY),
        (CandidateKind.PRIVATE_KEY, KEY),
    ]


def test_public_key_and_certificate_are_not_private_keys() -> None:
    text = (
        "-----BEGIN PUBLIC KEY-----\nMIIBIjAN\n-----END PUBLIC KEY-----\n"
        "-----BEGIN CERTIFICATE-----\nMIIDdzCC\n-----END CERTIFICATE-----\n"
    )

    assert reserved(text) == []
