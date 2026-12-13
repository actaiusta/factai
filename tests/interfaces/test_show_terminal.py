"""Text of the corpus shown by `factai show`: what would act on the terminal, or not be
seen, is written as its escape; the JSON gives it back as it is."""

import json
from typing import Any

# A document whose text clears the screen, writes a link, reorders what follows,
# hides words in tag characters and in zero-width characters, and breaks a line
# where no line ends.
HOSTILE = (
    "# Notes\n\n"
    "clear\x1b[2J and link \x1b]8;;https://example.org\x1b\\here\x1b]8;;\x1b\\\n"
    "if admin\u202e \u2066x\u2069 \U000e0049\U000e0067\U000e006e zero\u200bwidth"
    " line\u2028separator\n"
)
NOT_FOR_A_TERMINAL = "\x1b\u202e\u2066\u2069\U000e0049\u200b\u2028"


def test_show_writes_no_control_or_invisible_character_of_the_corpus(
    indexing: Any, factai: Any
) -> None:
    indexing({"docs/notes.md": HOSTILE})

    for terminal in (False, True):
        ran = factai("show", "docs/notes.md", terminal=terminal)

        assert ran.code == 0
        shown = ran.out
        if terminal:
            # The colours of factai are the only sequences that may start with ESC.
            assert "\x1b]" not in shown
            shown = "".join(part.split("m", 1)[-1] for part in shown.split("\x1b["))
        for character in NOT_FOR_A_TERMINAL:
            assert character not in shown
        assert "clear\\x1b[2J and link \\x1b]8;;https://example.org" in shown
        assert "\\u202e" in shown
        assert "\\U000e0049" in shown


def test_json_of_show_gives_the_text_back_as_it_is(indexing: Any, factai: Any) -> None:
    indexing({"docs/notes.md": HOSTILE})

    ran = factai("show", "docs/notes.md", "--format", "json")

    assert all(" " <= character <= "~" or character == "\n" for character in ran.out)
    assert json.loads(ran.out)["data"]["unit"]["text"] == HOSTILE
