"""Tests of the user and password written in base64 for the `Basic` scheme."""

import base64

import pytest

from factai.packs import CandidateKind, detect

NBSP = "\u00a0"


def encoded(text: str | bytes) -> str:
    data = text.encode() if isinstance(text, str) else text
    return base64.b64encode(data).decode()


def reserved(text: str) -> list[tuple[CandidateKind, str]]:
    return [(found.kind, text[found.start : found.end]) for found in detect(text)]


CREDENTIALS = encoded("anna:Tr0ub4dor3")


@pytest.mark.parametrize(
    "text",
    [
        "Authorization: Basic {}",
        "curl -H 'Authorization: basic {}' https://example.com",
        "BASIC\t{}",
        "Ba\u017fic {}",
        "BAS\u0130C {}",
        "bas\u0131c {}",
        "令Basic {}",
        'headers = {{"Authorization": "{}"}}',
        "AUTHOR\u0130ZAT\u0131ON='{}'",
        "authorization = '{}'",
        # Quotes written with a backslash: in a string of Python or of JSON, and in
        # a notebook, which keeps its cells as strings of JSON.
        'body = "{{\\"Authorization\\": \\"{}\\"}}"',
        '{{"payload": "{{\\"Authorization\\": \\"{}\\"}}"}}',
        '    "headers = {{\\"Authorization\\": \\"{}\\"}}\\n",',
        "s = '{{\\'authorization\\': \\'{}\\'}}'",
        'h = {{"Authorization": \\"{}\\"}}',
    ],
)
def test_credentials_in_base64_are_reserved(text: str) -> None:
    assert reserved(text.format(CREDENTIALS)) == [
        (CandidateKind.BASIC_CREDENTIALS, CREDENTIALS)
    ]


@pytest.mark.parametrize("password", ["Tr0ub4dor", "Tr0ub4do"])
def test_credentials_are_reserved_with_their_padding_or_without_it(
    password: str,
) -> None:
    padded = encoded(f"anna:{password}")
    bare = padded.rstrip("=")
    assert padded != bare

    assert reserved(f"Basic {padded}\nBasic {bare}\n") == [
        (CandidateKind.BASIC_CREDENTIALS, padded),
        (CandidateKind.BASIC_CREDENTIALS, bare),
    ]


def test_password_with_a_space_that_is_not_ascii_is_reserved() -> None:
    credentials = encoded(f"anna:Tr0ub{NBSP}4dor")

    assert reserved(f"Basic {credentials}") == [
        (CandidateKind.BASIC_CREDENTIALS, credentials)
    ]


@pytest.mark.parametrize(
    "text",
    [
        "Basic authentication is described below",
        "Basic access to the service",
        "Basic " + encoded("no colon here"),
        "Basic " + encoded("anna:"),
        "Basic " + encoded("anna:<password>"),
        "Basic " + encoded("anna:changeme"),
        "Basic " + encoded("anna:Tr0ub\x074dor"),
        "Basic " + encoded("anna:Tr0ub\u00854dor"),
        "Basic " + encoded(b"anna:\xff\xfe\xfd"),
        "Basic abcde",
        "Basics " + CREDENTIALS,
        "Authorization: " + CREDENTIALS,
        "xBasic " + CREDENTIALS,
        'note = "' + CREDENTIALS + '"',
        'body = "{\\"Authorization\\": \\"' + encoded("no colon here") + '\\"}"',
        'body = "{\\"note\\": \\"' + CREDENTIALS + '\\"}"',
    ],
)
def test_text_after_basic_that_is_not_a_user_and_a_password_stays_in_view(
    text: str,
) -> None:
    assert reserved(text) == []


def test_credentials_after_a_discarded_match_are_still_examined() -> None:
    """`basic basic …`: the first word takes the second for its value and is discarded."""
    assert reserved(f"basic basic {CREDENTIALS}") == [
        (CandidateKind.BASIC_CREDENTIALS, CREDENTIALS)
    ]
