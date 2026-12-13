"""What the detection reserves in a repository of secrets of every kind, character by character."""

from typing import Any

from factai.packs import detect


def test_each_file_has_reserved_its_secrets_and_nothing_else(planted: Any) -> None:
    """The same stretches with every version of Python: the suite runs on each of them."""
    reserved = {
        path: [
            (found.kind.value, text[found.start : found.end]) for found in detect(text)
        ]
        for path, text in planted.files.items()
    }

    assert reserved == planted.reserved
    assert len(planted.secrets()) + len(planted.missed) == 78


def test_secret_the_detection_does_not_reserve_is_only_the_one_declared(
    planted: Any,
) -> None:
    for secret in planted.missed:
        text = next(text for text in planted.files.values() if secret in text)
        start = text.index(secret)
        assert not any(found.start <= start < found.end for found in detect(text))
    assert list(planted.missed.values()) == ["high_entropy: 4.38 bits per character"]


def test_texts_that_resemble_a_secret_stay_in_view_but_the_word_after_password(
    planted: Any,
) -> None:
    """The first word after `Password:` is reserved: a value written without quotes."""
    reserved = [text for text in planted.resembling if detect(text)]

    assert len(planted.resembling) == 50
    assert reserved == ["Password: required"]
