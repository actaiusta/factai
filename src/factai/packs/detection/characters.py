"""The characters the rules name, listed here so that no interpreter decides them."""

ASCII_SPACES = " \t\n\r\f\v"

# The 29 characters Python 3.11 to 3.13 call spaces, written out: a later
# interpreter may call others so, and the same text must give the same result.
LISTED_SPACES = (
    "\t\n\v\f\r\x1c\x1d\x1e\x1f \x85\xa0\u1680"
    "\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a"
    "\u2028\u2029\u202f\u205f\u3000"
)

# Characters a reader does not see: controls that are not listed spaces, format
# characters, and those Unicode says to ignore when a text is displayed.
_INVISIBLE_RANGES = (
    (0x0000, 0x0008),
    (0x000E, 0x001B),
    (0x007F, 0x0084),
    (0x0086, 0x009F),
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
    (0x202A, 0x202E),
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

_FULLWIDTH_ASCII = range(0xFF01, 0xFF5F)
_FULLWIDTH_OFFSET = 0xFEE0
# U+FF1D is among the full-width forms; these are the other signs drawn like `=`.
_EQUALS_SIGNS = "\ufe66\u207c\u208c"
# Letters a search without regard to case takes for `s` and `i`.
_LETTERS = {"\u017f": "s", "\u0131": "i", "\u0130": "I"}


def to_plain_line() -> dict[int, str | None]:
    """Return the table that rewrites a line so that a disguised word reads as written.

    A line break stays a line break: lines keep their number and their order.
    """
    table: dict[int, str | None] = {
        code: None
        for first, last in _INVISIBLE_RANGES
        for code in range(first, last + 1)
    }
    table.update(dict.fromkeys(map(ord, LISTED_SPACES), " "))
    table[ord("\n")] = "\n"
    table.update({code: chr(code - _FULLWIDTH_OFFSET) for code in _FULLWIDTH_ASCII})
    table.update(dict.fromkeys(map(ord, _EQUALS_SIGNS), "="))
    table.update({ord(letter): plain for letter, plain in _LETTERS.items()})
    return table
