"""Tests of the user and password written in an address."""

import pytest

from factai.packs import CandidateKind, detect

NBSP = "\u00a0"


def reserved(text: str) -> list[tuple[CandidateKind, str]]:
    return [(found.kind, text[found.start : found.end]) for found in detect(text)]


@pytest.mark.parametrize(
    ("text", "credentials"),
    [
        ("postgres://anna:Tr0ub4dor3@db.example:5432/app", "anna:Tr0ub4dor3"),
        ("DATABASE_URL=mysql+pymysql://app:s3cr3t@10.0.0.5/shop", "app:s3cr3t"),
        ("(see https://anna:pw@host/path)", "anna:pw"),
        ('git clone "https://bot:Tr0ub4dor3@git.example/r.git"', "bot:Tr0ub4dor3"),
        ("redis://default:pa:ss:word@cache:6379", "default:pa:ss:word"),
        ("令https://anna:Tr0ub4dor3@host", "anna:Tr0ub4dor3"),
    ],
)
def test_user_and_password_of_an_address_are_reserved_and_the_host_is_not(
    text: str, credentials: str
) -> None:
    assert reserved(text) == [(CandidateKind.URL_CREDENTIALS, credentials)]


@pytest.mark.parametrize(
    "text",
    [
        "https://example.com/path",
        "https://anna@host/path",
        "https://host:8080/a@b",
        "https://host/a:b@c",
        "mailto:anna@example.com",
        "user:password@host",
        "https://anna:<password>@host",
        "https://anna:${DB_PASSWORD}@host",
        "https://anna:{{ password }}@host",
        "https://anna:changeme@host",
        "https://anna:xxxx@host",
        "https://anna:****@host",
        "https://user: password@host",
    ],
)
def test_address_without_a_password_or_with_a_placeholder_stays_in_view(
    text: str,
) -> None:
    assert reserved(text) == []


def test_password_with_a_space_that_is_not_ascii_is_reserved_whole() -> None:
    """Read with the Unicode spaces alone, the password would end before its `@`."""
    credentials = f"anna:Tr0ub{NBSP}4dor3"

    assert reserved(f"https://{credentials}@host/") == [
        (CandidateKind.URL_CREDENTIALS, credentials)
    ]


def test_address_after_one_with_a_placeholder_is_still_examined() -> None:
    """A discarded address must not hide the one that starts inside it."""
    text = "a://u:<p>@b://anna:Tr0ub4dor3@host"

    assert reserved(text) == [(CandidateKind.URL_CREDENTIALS, "anna:Tr0ub4dor3")]
