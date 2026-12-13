"""Tests of the credential given to an `Authorization` field after a scheme other than `Basic`."""

import pytest

from factai.packs import CandidateKind, detect

# Hexadecimal and in small letters: no other rule reserves a token written like this.
HEXADECIMAL = "9f8a7c6d5e4b3a2f1e0d9c8b7a6f5e4d3c2b1a0f"
SMALL = "a1b2c3d4e5f6g7h8i9j0k1l2"


def reserved(text: str) -> list[tuple[CandidateKind, str]]:
    return [(found.kind, text[found.start : found.end]) for found in detect(text)]


@pytest.mark.parametrize(
    "text",
    [
        'HEADERS = {{"Authorization": "Bearer {}"}}',
        'headers["Authorization"] = "Bearer {}"',
        'curl -H "Authorization: Bearer {}" https://api.example.com',
        "Authorization: Bearer {}",
        "authorization: bearer {}",
        "BEARER\t{}",
        "令Bearer {}",
        'DRF = {{"Authorization": "Token {}"}}',
        "Authorization: Token {}",
        "AUTHORİZATıON: Token {}",
        "authorization='Token {}'",
        # Quotes written with a backslash: in a string of Python or of JSON, and in
        # a notebook, which keeps its cells as strings of JSON.
        'body = "{{\\"Authorization\\": \\"Token {}\\"}}"',
        '    "headers = {{\\"Authorization\\": \\"Bearer {}\\"}}\\n",',
    ],
)
@pytest.mark.parametrize("token", [HEXADECIMAL, SMALL])
def test_credential_after_a_scheme_is_reserved(text: str, token: str) -> None:
    assert reserved(text.format(token)) == [
        (CandidateKind.AUTHORIZATION_CREDENTIALS, token)
    ]


def test_credential_keeps_its_padding() -> None:
    padded = "dGVzdDEyMzQ1Njc4OQ=="

    assert reserved(f"Authorization: Bearer {padded}") == [
        (CandidateKind.AUTHORIZATION_CREDENTIALS, padded)
    ]


@pytest.mark.parametrize(
    "text",
    [
        # Placeholders and references: what goes there is written elsewhere.
        'EXAMPLE = {"Authorization": "Bearer {token}"}',
        'curl -H "Authorization: Bearer $TOKEN"',
        'curl -H "Authorization: Bearer ${API_TOKEN}"',
        "Authorization: Bearer <your-token>",
        "Authorization: Bearer xxxxxxxxxxxx",
        # Words: prose, or a name.
        "Bearer authentication sends a token in each request.",
        "Bearer tokenvalue",
        "Authorization: Token placeholder",
        "authorization = request.headers.get('Authorization')",
        'Authorization: Digest username="anna", realm="api"',
        # Too short to be a credential.
        "Bearer abc123",
    ],
)
def test_text_that_is_not_a_credential_stays_in_view(text: str) -> None:
    assert reserved(text) == []


def test_basic_scheme_keeps_its_own_rule() -> None:
    """`Basic` is decoded by its rule: the scheme of this one is any other."""
    credentials = "YW5uYTpUcjB1YjRkb3Iz"

    assert reserved(f"Authorization: Basic {credentials}") == [
        (CandidateKind.BASIC_CREDENTIALS, credentials)
    ]


def test_a_discarded_match_does_not_hide_the_credential_after_it() -> None:
    text = f"Bearer authentication, as in Bearer {HEXADECIMAL}"

    assert reserved(text) == [(CandidateKind.AUTHORIZATION_CREDENTIALS, HEXADECIMAL)]


@pytest.mark.parametrize(
    "text",
    ["Authorization: Bearer {}", 'body = "{{\\"Authorization\\": \\"Bearer {}\\"}}"'],
)
def test_base64_after_bearer_is_a_credential_of_this_rule_not_of_basic(
    text: str,
) -> None:
    """A user and a password in base64 after `Bearer` are still a credential."""
    credentials = "YW5uYTpUcjB1YjRkb3Iz"

    assert reserved(text.format(credentials)) == [
        (CandidateKind.AUTHORIZATION_CREDENTIALS, credentials)
    ]
