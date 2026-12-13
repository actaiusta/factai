"""What reaches a terminal: no character that acts on it, none that a reader cannot see."""

from factai.packs.detection.characters import to_plain_line
from factai.view import for_terminal

LINE_BREAK, TAB = 0x0A, 0x09
SEPARATORS = {0x2028, 0x2029}


def escaped(code: int) -> str:
    if code < 0x100:
        return f"\\x{code:02x}"
    if code < 0x10000:
        return f"\\u{code:04x}"
    return f"\\U{code:08x}"


def test_sequences_and_characters_of_the_defence_never_reach_the_terminal() -> None:
    corpus_text = (
        "clear\x1b[2J link\x1b]8;;https://example.org\x1b\\here\x1b]8;;\x1b\\"
        " if admin\u202e \u2066x\u2069 \U000e0049\U000e0067\U000e006e"
        " zero\u200bwidth line\u2028separator"
    )

    shown = for_terminal(corpus_text)

    assert "\x1b" not in shown
    for character in "\u202e\u2066\u2069\U000e0049\u200b\u2028":
        assert character not in shown
        assert escaped(ord(character)) in shown
    assert shown.count("\\x1b") == 5


def test_every_character_escaped_is_a_control_an_invisible_character_or_a_separator() -> (
    None
):
    """The protection rules list the invisible characters of their Unicode version;
    the terminal escapes those, every control but line break and tab, and the two
    separators of lines and paragraphs, which the rules count as spaces.
    """
    invisible = {code for code, plain in to_plain_line().items() if plain is None}
    controls = set(range(0x20)) | set(range(0x7F, 0xA0))
    escaped_set = (invisible | controls | SEPARATORS) - {LINE_BREAK, TAB}
    every = [code for code in range(0x110000) if not 0xD800 <= code <= 0xDFFF]

    shown = for_terminal("".join(map(chr, every)))

    assert shown == "".join(
        escaped(code) if code in escaped_set else chr(code) for code in every
    )


def test_text_a_reader_sees_passes_unchanged() -> None:
    text = "def send(self):\n\treturn 'caffè', \"漢字\", а, \\u202e\n"

    assert for_terminal(text) == text
