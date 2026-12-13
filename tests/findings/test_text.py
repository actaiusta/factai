"""Tests of the comparison of texts: spaces count as one, and every place is found again."""

import random
import re

import pytest

from factai.findings.text import Normalised, normalised_quote, normalised_statement


def test_only_spaces_and_line_ends_are_reduced() -> None:
    """Case, punctuation and every other character stay: a citation copies them exactly."""
    written = "  def  send(self,\trequest):\r\n\f\v   Return\u00a0X  "

    assert normalised_quote(written) == "def send(self, request): Return\u00a0X"
    assert normalised_quote(" \n\t ") == ""


def test_statement_is_compared_in_one_spelling_of_its_characters() -> None:
    assert normalised_statement(" The café\n is  open ") == "The café is open"


def naive_occurrences(text: str, quote: str) -> list[tuple[int, int]]:
    """Every stretch of a text that reads as the citation once its spaces are reduced."""
    pattern = "".join(
        r"[ \t\n\r\f\v]+" if char == " " else re.escape(char) for char in quote
    )
    found = []
    for start in range(len(text)):
        match = re.compile(pattern).match(text, start)
        if match and text[start] not in " \t\n\r\f\v":
            found.append((start, match.end()))
    return found


@pytest.mark.parametrize("seed", range(8))
def test_each_occurrence_is_the_stretch_of_the_text_that_reads_as_the_citation(
    seed: int,
) -> None:
    chosen = random.Random(seed)  # noqa: S311 - a fixed sequence, not a secret
    text = "".join(chosen.choice("ab \n\t") for _ in range(400))
    compared = Normalised(text)

    for quote in ("a", "ab", "a b", "b a b", "aa", "a a", "ba b ab"):
        found = list(compared.occurrences(quote))
        assert found == naive_occurrences(text, quote)
        assert all(normalised_quote(text[start:end]) == quote for start, end in found)


@pytest.mark.parametrize("seed", range(4))
def test_first_compared_character_at_or_after_a_place_is_the_one_found_by_looking(
    seed: int,
) -> None:
    chosen = random.Random(seed)  # noqa: S311 - a fixed sequence, not a secret
    text = "".join(chosen.choice("abc \n") for _ in range(200))
    compared = Normalised(text)
    origins = [compared.origin(index) for index in range(len(compared.text))]

    for place in range(len(text) + 1):
        by_looking = next(
            (index for index, origin in enumerate(origins) if origin >= place),
            len(compared.text),
        )
        assert compared.index_from(place) == by_looking
