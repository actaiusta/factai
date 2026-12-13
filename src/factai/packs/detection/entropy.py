"""Long strings whose characters look drawn at random."""

import math
import re
from bisect import bisect_right
from collections import Counter
from collections.abc import Iterator
from fractions import Fraction

from .expressions import SPACE_MEANINGS, Span

_SEQUENCE = re.compile(r"[A-Za-z0-9+/=_-]{20,}")
_HEXADECIMAL = re.compile(r"[0-9A-Fa-f]+")
_UPPER, _LOWER, _DIGIT = (re.compile(one) for one in ("[A-Z]", "[a-z]", "[0-9]"))
_ALPHABETS = ("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz", "0123456789")
_ALPHABET_RUN = 10
_ALPHABET_RUNS = tuple(
    alphabet[start : start + _ALPHABET_RUN]
    for alphabet in _ALPHABETS
    for start in range(len(alphabet) - _ALPHABET_RUN + 1)
)
# The least number of bits for each character: four and a half.
_LEAST_BITS = Fraction(9, 2)
_LEAST_BITS_ROUNDED = float(_LEAST_BITS)
_NEAR_THE_THRESHOLD = 1e-9
# Blocks whose content is public by nature and looks random.
_PUBLIC_BLOCK_LINE = re.compile(
    r"-----(BEGIN|END) "
    r"(CERTIFICATE|CERTIFICATE REQUEST|PUBLIC KEY|PGP PUBLIC KEY BLOCK)-----"
)


def find(text: str) -> Iterator[Span]:
    public = _public_blocks(text)
    for start, end in sorted(_sequences_outside_addresses(text)):
        if _looks_random(text[start:end]) and not _is_inside(public, start, end):
            yield start, end


def _sequences_outside_addresses(text: str) -> set[Span]:
    """Return the sequences whose word is not an address or a path, by either meaning."""
    sequences: set[Span] = set()
    for spaces in SPACE_MEANINGS:
        # A sequence has no space in it, so it lies whole in a word at least as long.
        for word in spaces.long_words.finditer(text):
            if text.startswith("/", word.start()) or "://" in word[0]:
                continue
            sequences.update(
                found.span()
                for found in _SEQUENCE.finditer(text, word.start(), word.end())
            )
    return sequences


def _looks_random(sequence: str) -> bool:
    return (
        _UPPER.search(sequence) is not None
        and _LOWER.search(sequence) is not None
        and _DIGIT.search(sequence) is not None
        and _HEXADECIMAL.fullmatch(sequence) is None
        and not any(run in sequence for run in _ALPHABET_RUNS)
        and _has_enough_entropy(sequence)
    )


def _has_enough_entropy(sequence: str) -> bool:
    """Tell whether the Shannon entropy of the characters is at least 4.5 bits each."""
    counts = sorted(Counter(sequence).values())
    length = len(sequence)
    bits = math.log2(length) - sum(n * math.log2(n) for n in counts) / length
    if abs(bits - _LEAST_BITS_ROUNDED) > _NEAR_THE_THRESHOLD:
        return bits > _LEAST_BITS_ROUNDED
    # At the threshold the rounding of the machine would decide: whole numbers do.
    # 32 characters, 16 written once and 8 twice, have exactly 4.5 bits each.
    shared = math.gcd(*counts)
    counts = [n // shared for n in counts]
    length //= shared
    # Both sides raised to the denominator, so that half a bit is a whole number.
    halves, parts = _LEAST_BITS.as_integer_ratio()
    needed = 2 ** (halves * length) * math.prod(n ** (parts * n) for n in counts)
    return bool(length ** (parts * length) >= needed)


def _public_blocks(text: str) -> list[Span]:
    """Return the blocks, each from the last opening line before a closing line of its kind.

    An opening line that is never closed opens nothing: alone, it must not put the
    rest of a file in view.
    """
    blocks: list[Span] = []
    opened: tuple[int, str] | None = None
    for line in _PUBLIC_BLOCK_LINE.finditer(text):
        if line[1] == "BEGIN":
            opened = line.start(), line[2]
        elif opened is not None and opened[1] == line[2]:
            blocks.append((opened[0], line.end()))
            opened = None
    return blocks


def _is_inside(blocks: list[Span], start: int, end: int) -> bool:
    last_before = bisect_right(blocks, start, key=lambda block: block[0]) - 1
    return last_before >= 0 and end <= blocks[last_before][1]
