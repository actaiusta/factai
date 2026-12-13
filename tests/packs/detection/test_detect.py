"""Tests of the result of the detection: one reserved stretch where candidates overlap."""

from factai.packs import Candidate, CandidateKind, detect

AWS_KEY = "AKIA" + "ABCD2345" * 2
GITHUB_TOKEN = "ghp_" + "a1B2" * 9
VALUE = "Girasole2019!x"
KEY_START = "-----BEGIN RSA PRIVATE KEY-----"
KEY_END = "-----END RSA PRIVATE KEY-----"


def reserved(text: str) -> list[tuple[CandidateKind, str]]:
    return [(found.kind, text[found.start : found.end]) for found in detect(text)]


def test_text_without_secrets_has_no_reserved_stretch() -> None:
    text = "def add(first, second):\n    return first + second\n"

    assert detect(text) == ()
    assert detect("") == ()


def test_stretches_come_in_the_order_of_the_text_whatever_their_kind() -> None:
    text = (
        f"=== QUESTION ===\nurl = https://anna:{VALUE}@host\n"
        f'password = "{VALUE}"\nkey {AWS_KEY}\n'
    )

    assert detect(text) == (
        Candidate(0, 16, CandidateKind.PROMPT_DELIMITER),
        Candidate(31, 50, CandidateKind.URL_CREDENTIALS),
        Candidate(68, 82, CandidateKind.SECRET_ASSIGNMENT),
        Candidate(88, 108, CandidateKind.KNOWN_TOKEN),
    )


def test_candidate_inside_a_longer_one_takes_its_kind() -> None:
    """The placeholder that replaces the text names one kind."""
    address = f"https://bot:{GITHUB_TOKEN}@git.example/r.git"
    assignment = f'password = "prefix-{AWS_KEY}-suffix"'

    assert reserved(f"{address}\n{assignment}\n") == [
        (CandidateKind.URL_CREDENTIALS, f"bot:{GITHUB_TOKEN}"),
        (CandidateKind.SECRET_ASSIGNMENT, f"prefix-{AWS_KEY}-suffix"),
    ]


def test_candidates_of_the_same_length_take_the_kind_that_comes_first() -> None:
    assert reserved(f'api_key = "{AWS_KEY}"\n') == [
        (CandidateKind.KNOWN_TOKEN, AWS_KEY)
    ]


def test_candidates_that_overlap_in_part_become_one_stretch() -> None:
    """A quoted value that opens a key: reserved from the value to the end of the key."""
    value = f"backup {KEY_START}"
    whole = f"{value}'\nMIIEpAIBAAKCAQEA\n{KEY_END}"

    assert reserved(f"password = '{whole}\nafter\n") == [
        (CandidateKind.PRIVATE_KEY, whole)
    ]


def test_candidates_that_touch_without_overlapping_stay_two() -> None:
    assert reserved(f"{AWS_KEY}{AWS_KEY}") == [
        (CandidateKind.KNOWN_TOKEN, AWS_KEY),
        (CandidateKind.KNOWN_TOKEN, AWS_KEY),
    ]


def test_positions_count_characters_also_outside_the_basic_plane() -> None:
    text = f"\U0001f511\U00031350 {AWS_KEY}"

    assert detect(text) == (Candidate(3, 23, CandidateKind.KNOWN_TOKEN),)


def test_kinds_keep_their_order_and_the_words_that_replace_a_reserved_text() -> None:
    """The order decides between equal candidates, the words enter every obscured text."""
    assert [(kind.value, kind.label) for kind in CandidateKind] == [
        ("private_key", "private key"),
        ("url_credentials", "credentials in URL"),
        ("known_token", "known token"),
        ("secret_assignment", "secret value"),
        ("basic_credentials", "basic credentials"),
        ("authorization_credentials", "authorization credentials"),
        ("high_entropy", "high-entropy string"),
        ("prompt_delimiter", "prompt delimiter"),
    ]
