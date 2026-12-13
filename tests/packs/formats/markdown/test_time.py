"""Tests of the time of the Markdown format on texts built to make a search slow."""

import time

import pytest

from factai.packs import named_units
from factai.packs.formats.markdown import MARKDOWN

NBSP = "\u00a0"
KIB = 1024

# Each text: how it starts, the piece repeated up to its size, how it ends.
TEXTS = {
    "only line feeds": ("", "\n", ""),
    "only carriage returns": ("", "\r", ""),
    "only letters": ("", "a", ""),
    "only tabs": ("", "\t", ""),
    "titles of one sign": ("", "#\n", ""),
    "titles of one word": ("", "# a\n", ""),
    "titles of the same word, each deeper": ("", "# a\n## a\n### a\n#### a\n", ""),
    "titles without text": ("", "## ##\n", ""),
    "underlines": ("", "===\n", ""),
    "rules and underlined titles": ("", "a\n---\n", ""),
    "titles in fences opened and closed": ("", "```\n# a\n", ""),
    "one title of signs": ("# ", "#", ""),
    "one title of spaces": ("# ", " ", ""),
    "one title of spaces that are not ASCII": ("# ", NBSP, ""),
    "one title that opens brackets": ("# ", "[", ""),
    "one title of brackets": ("# ", "[]", ""),
    "one title of links by label": ("# ", "[a][b]", ""),
    "one title that opens links": ("# ", "[a](", ""),
    "one title that opens images": ("# ", "![", ""),
    "one title of backticks": ("# ", "`", ""),
    "one title of backticks in runs, each longer": ("# ", None, ""),
    "one title of emphasis signs": ("# ", "*", ""),
    "one title of emphasis that opens and closes": ("# ", "*a_", ""),
    "one title of emphasis of every kind": ("# ", "*a **b _c __d ", ""),
    "one title of signs that open a tag": ("# ", "<", ""),
    "one title of tags never closed": ("# ", "<a ", ""),
    "one title of comments never closed": ("# ", "<!--", ""),
    "one title of ampersands": ("# ", "&", ""),
    "one title of entities": ("# ", "&amp;", ""),
    "one title of backslashes": ("# ", "\\", ""),
    "one underlined title of many lines": ("", "a\n", "===\n"),
    "one underlined title of lines that break": ("", "a  \n", "===\n"),
    "front matter never closed": ("---\n", "a\n", ""),
    "front matter closed at the end": ("---\n", "a\n", "---\n# a\n"),
    "quotes inside quotes": ("", ">", ""),
    "titles in quotes inside quotes": ("", "> > > > > > > > > > > > # a\n", ""),
    "lists inside lists": ("", "- ", ""),
    "list items": ("", "- a\n", ""),
    "definitions of labels": ("", "[a]: b\n", ""),
    "definitions of labels never closed": ("", "[a]: <b ", ""),
    "rows of a table": ("| a | b |\n|---|---|\n", "| a | b |\n", ""),
    "one row of many cells": ("", "|", ""),
    "blocks of tags": ("", "<div>\n", ""),
}


def text_of(built_from: str, size: int) -> str:
    start, piece, end = TEXTS[built_from]
    if piece is None:
        runs, length = [], 0
        while length * length < 2 * size:
            length += 1
            runs.append("`" * length)
        return start + " ".join(runs) + end
    return start + piece * (size // len(piece.encode()) + 1) + end


def seconds_for(text: str) -> float:
    started = time.perf_counter()
    tree = MARKDOWN.parse(text)
    named_units(tree, text, (), MARKDOWN)
    return time.perf_counter() - started


@pytest.mark.parametrize("built_from", TEXTS)
def test_time_does_not_grow_with_the_square_of_the_text(built_from: str) -> None:
    """Four times the text in about four times the time; with a quadratic search, sixteen.

    Compared with itself, not with a clock: under coverage on Python 3.11 a linear
    text took 2.2 and 3.1 seconds at 32 KiB, against a limit of 2.
    """
    smaller = seconds_for(text_of(built_from, 8 * KIB))
    larger = seconds_for(text_of(built_from, 32 * KIB))

    # The quarter of a second keeps texts read in milliseconds out of the noise.
    assert larger < 8 * smaller + 0.25


@pytest.mark.performance
@pytest.mark.parametrize("built_from", TEXTS)
def test_time_of_a_large_document_grows_as_its_size(built_from: str) -> None:
    """Four times the text in about four times the time: eight, with a second, is the limit."""
    smaller = seconds_for(text_of(built_from, 256 * KIB))
    larger = seconds_for(text_of(built_from, 1024 * KIB))

    assert larger < 8 * smaller + 1.0
