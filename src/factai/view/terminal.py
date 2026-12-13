"""Text for a terminal: what would act on it or not be seen is written as its escape."""

# Controls act on the terminal: a clear screen, a link, a line written over.
_CONTROLS = ((0x00, 0x08), (0x0B, 0x1F), (0x7F, 0x9F))
# Characters a reader does not see, or that reorder what follows: the format
# characters and those Unicode says to ignore, of the version the protection rules
# fix, with the separators of lines and paragraphs. Written out, so that no
# interpreter decides them.
_INVISIBLE = (
    (0x00AD, 0x00AD),
    (0x034F, 0x034F),
    (0x0600, 0x0605),
    (0x061C, 0x061C),
    (0x06DD, 0x06DD),
    (0x070F, 0x070F),
    (0x0890, 0x0891),
    (0x08E2, 0x08E2),
    (0x115F, 0x1160),
    (0x17B4, 0x17B5),
    (0x180B, 0x180F),
    (0x200B, 0x200F),
    (0x2028, 0x202E),
    (0x2060, 0x206F),
    (0x3164, 0x3164),
    (0xFE00, 0xFE0F),
    (0xFEFF, 0xFEFF),
    (0xFFA0, 0xFFA0),
    (0xFFF0, 0xFFFB),
    (0x110BD, 0x110BD),
    (0x110CD, 0x110CD),
    (0x13430, 0x1343F),
    (0x1BCA0, 0x1BCA3),
    (0x1D173, 0x1D17A),
    (0xE0000, 0xE0FFF),
)


def _escape(code: int) -> str:
    if code < 0x100:
        return f"\\x{code:02x}"
    if code < 0x10000:
        return f"\\u{code:04x}"
    return f"\\U{code:08x}"


_TABLE = {
    code: _escape(code)
    for first, last in _CONTROLS + _INVISIBLE
    for code in range(first, last + 1)
}


def for_terminal(text: str) -> str:
    """Return text as it may reach a terminal; line breaks and tabs stay."""
    return text.translate(_TABLE)


_LINE_BREAKS = {ord("\n"): "\\x0a", ord("\t"): "\\x09"}


def on_one_line(text: str) -> str:
    """Return text as it may reach a terminal inside a line: line breaks and tabs too escaped."""
    return for_terminal(text).translate(_LINE_BREAKS)
