"""What a command writes to the console: corpus text neutralized, only factai's own colours."""

import re
from typing import Any

FIRST = "# Notes\n\nThe cache is cleared on every restart.\n"
CHANGED = "# Notes\n\nThe cache is kept across restarts.\n"
# Characters a path may hold: they reorder the text after them or are not seen.
# Brackets and colons a library would read as markup or as an emoji.
PATH = "docs/[red]notes[/red]:fire:\u202e\u200b\U000e0041.md"
KEY = f"main:{PATH}"
CLAIM = {
    "statement": "The cache is cleared on every restart.",
    "citations": [{"quote": "The cache is cleared on every restart."}],
}
OWN_COLOURS = re.compile(r"\x1b\[[0-9;]*m")


def decayed_in_a_path_with_invisible_characters(indexing: Any) -> None:
    corpus = indexing({PATH: FIRST})
    observed, _ = corpus.observe(
        "What happens to the cache?", [KEY], [indexing.answer(CLAIM)]
    )
    corpus.accumulate(observed)
    corpus.checkout.write(PATH, CHANGED)


def test_path_in_the_console_shows_its_invisible_characters_escaped(
    indexing: Any, factai: Any
) -> None:
    decayed_in_a_path_with_invisible_characters(indexing)

    ran = factai("status")

    assert ran.code == 0
    assert "docs/[red]notes[/red]:fire:\\u202e\\u200b\\U000e0041.md" in ran.out
    for character in "\u202e\u200b\U000e0041\x1b":
        assert character not in ran.out + ran.err


def test_terminal_receives_only_the_colours_of_factai(
    indexing: Any, factai: Any
) -> None:
    decayed_in_a_path_with_invisible_characters(indexing)

    coloured = factai("status", terminal=True)
    plain = factai("status")

    assert coloured.code == plain.code == 0
    assert OWN_COLOURS.search(coloured.out)
    assert "\x1b" not in OWN_COLOURS.sub("", coloured.out)
    assert OWN_COLOURS.sub("", coloured.out) == plain.out


def test_no_colour_when_the_user_asks_for_none(indexing: Any, factai: Any) -> None:
    decayed_in_a_path_with_invisible_characters(indexing)

    ran = factai("status", terminal=True, environment={"TERM": "dumb"})

    assert "\x1b" not in ran.out
