"""Tests of the hidden form of a text: what replaces a reserved stretch, and where things fall."""

import random

import pytest

from factai.corpus import Replacement
from factai.corpus.obscuring import (
    Lines,
    Obscurer,
    Reserved,
    numbered,
    placeholders_in,
    stretch_text,
)
from factai.packs import Candidate, CandidateKind

KEY = (
    "-----BEGIN PRIVATE KEY-----\nMIIEvQIBADAN\nBgkqhkiG9w0B\n-----END PRIVATE KEY-----"
)


def reserved_at(text: str, *secrets: tuple[str, CandidateKind]) -> tuple[Reserved, ...]:
    """Reserve the first occurrence of each given piece of the text."""
    found = [
        Candidate(text.index(secret), text.index(secret) + len(secret), kind)
        for secret, kind in secrets
    ]
    return numbered(sorted(found, key=lambda one: one.start))


@pytest.mark.parametrize(
    ("kind", "label"),
    [
        (CandidateKind.PRIVATE_KEY, "private key"),
        (CandidateKind.URL_CREDENTIALS, "credentials in URL"),
        (CandidateKind.KNOWN_TOKEN, "known token"),
        (CandidateKind.SECRET_ASSIGNMENT, "secret value"),
        (CandidateKind.BASIC_CREDENTIALS, "basic credentials"),
        (CandidateKind.AUTHORIZATION_CREDENTIALS, "authorization credentials"),
        (CandidateKind.HIGH_ENTROPY, "high-entropy string"),
        (CandidateKind.PROMPT_DELIMITER, "prompt delimiter"),
    ],
)
def test_placeholder_names_the_kind_and_the_place_among_the_reserved_of_the_document(
    kind: CandidateKind, label: str
) -> None:
    assert Reserved(4, 9, kind, 12).placeholder == f"‹reserved: {label} #12›"


@pytest.mark.parametrize("kind", list(CandidateKind))
def test_replacement_tells_the_kind_its_placeholder_names(kind: CandidateKind) -> None:
    placeholder = Reserved(4, 9, kind, 12).placeholder

    assert Replacement(4, 9, placeholder).kind is kind


def test_placeholder_that_names_no_kind_tells_none() -> None:
    with pytest.raises(ValueError, match="names no kind"):
        _ = Replacement(0, 3, "‹reserved: password #1›").kind


def test_position_after_a_secret_does_not_tell_how_long_the_secret_is() -> None:
    """Counted in the file, the stretch of this line is 22 wide: 10 less gives the 12 of the password."""
    short = "Password: Girasole2019\nnext line\n"
    long = "Password: Girasole2019-e-molto-altro-ancora\nnext line\n"
    stretches = []
    for text, secret in (
        (short, "Girasole2019"),
        (long, "Girasole2019-e-molto-altro-ancora"),
    ):
        obscurer = Obscurer(
            text, reserved_at(text, (secret, CandidateKind.SECRET_ASSIGNMENT))
        )
        line_end = text.index("\n")
        stretches.append(
            (obscurer.of(0, line_end), obscurer.of(line_end + 1, len(text)))
        )

    assert stretches[0] == stretches[1]
    line, following = stretches[0]
    assert line.text == "Password: ‹reserved: secret value #1›"
    assert (line.start, line.end) == (0, len(line.text))
    assert following.text == "next line\n"
    assert following.start == len(line.text) + 1


def test_reserved_lines_leave_their_line_ends_so_every_line_keeps_its_number() -> None:
    text = f"before\nkey = '''{KEY}'''\nafter\nlast\n"
    obscurer = Obscurer(text, reserved_at(text, (KEY, CandidateKind.PRIVATE_KEY)))

    assert obscurer.document == (
        "before\nkey = '''‹reserved: private key #1›\n\n\n'''\nafter\nlast\n"
    )
    assert obscurer.document.split("\n").index("after") == text.split("\n").index(
        "after"
    )


def test_reserved_stretch_cut_by_the_end_of_a_unit_is_replaced_in_both_parts() -> None:
    """Each part shows the whole placeholder and only the line ends it contains."""
    text = f"def first():\n    k = '''{KEY}'''\n"
    split = text.index("MIIEvQIBADAN") + 5
    obscurer = Obscurer(text, reserved_at(text, (KEY, CandidateKind.PRIVATE_KEY)))
    placeholder = "‹reserved: private key #1›"

    before = obscurer.of(0, split)
    after = obscurer.of(split, len(text))

    assert before.text == f"def first():\n    k = '''{placeholder}\n"
    assert after.text == f"{placeholder}\n\n'''\n"
    # In the hidden form of the document each ends, or starts, with all that replaces the key.
    document = obscurer.document
    assert document[before.start : before.end] == before.text + "\n\n"
    assert document[after.start : after.end] == f"{placeholder}\n\n\n'''\n"
    assert (before.dropped_at_end, after.dropped_after_first) == (2, 1)
    for stretch in (before, after):
        assert stretch.text == stretch_text(
            document,
            stretch.start,
            stretch.end,
            stretch.dropped_after_first,
            stretch.dropped_at_end,
        )


def test_stretch_inside_one_reserved_stretch_has_nothing_to_show() -> None:
    text = f"x = '''{KEY}'''\n"
    start = text.index("MIIEvQIBADAN")
    obscurer = Obscurer(text, reserved_at(text, (KEY, CandidateKind.PRIVATE_KEY)))

    inside = obscurer.of(start, start + 20)
    whole = obscurer.of(0, len(text))

    assert inside.all_reserved
    assert inside.text == "‹reserved: private key #1›\n"
    assert not whole.all_reserved


def test_stretch_covered_by_adjacent_reserved_stretches_has_nothing_to_show() -> None:
    text = "aaaabbbbcc"
    reserved = numbered(
        [
            Candidate(0, 4, CandidateKind.KNOWN_TOKEN),
            Candidate(4, 8, CandidateKind.HIGH_ENTROPY),
        ]
    )
    obscurer = Obscurer(text, reserved)

    assert obscurer.of(2, 8).all_reserved
    assert obscurer.of(2, 8).reserved_count == 2
    assert not obscurer.of(2, 9).all_reserved


def test_placeholder_is_the_same_in_every_stretch_that_holds_the_reserved_one() -> None:
    """The number is of the document: a unit and the unit that contains it show the same text."""
    text = "a = 'tokenAAAA'\n\ndef f():\n    b = 'tokenBBBB'\n"
    reserved = reserved_at(
        text,
        ("tokenAAAA", CandidateKind.KNOWN_TOKEN),
        ("tokenBBBB", CandidateKind.KNOWN_TOKEN),
    )
    obscurer = Obscurer(text, reserved)

    function = obscurer.of(text.index("def"), len(text))

    assert "known token #2" in function.text and "#1" not in function.text
    assert function.text in obscurer.document
    assert (function.first_reserved, function.reserved_count) == (1, 1)


def hidden_by_definition(
    text: str, reserved: tuple[Reserved, ...], start: int, end: int
) -> str:
    """The hidden form of a stretch, written from its definition one character at a time."""
    written = []
    position = start
    while position < end:
        inside = next((r for r in reserved if r.start <= position < r.end), None)
        if inside is None:
            written.append(text[position])
            position += 1
        else:
            until = min(end, inside.end)
            written.append(
                inside.placeholder + "\n" * text.count("\n", position, until)
            )
            position = until
    return "".join(written)


def test_any_stretch_of_any_text_is_hidden_as_its_definition_says() -> None:
    """Texts, reserved stretches and units drawn by chance, the same at every run."""
    chance = random.Random(20261114)  # noqa: S311 - a fixed sequence, not a secret
    for _ in range(300):
        text = "".join(chance.choice("ab \n\n‹›") for _ in range(chance.randint(0, 60)))
        cuts = sorted(
            chance.sample(
                range(len(text) + 1), min(len(text) + 1, chance.choice((0, 2, 4, 6)))
            )
        )
        candidates = [
            Candidate(cuts[i], cuts[i + 1], chance.choice(list(CandidateKind)))
            for i in range(0, len(cuts) - 1, 2)
            if cuts[i] < cuts[i + 1]
        ]
        reserved = numbered(candidates)
        obscurer = Obscurer(text, reserved)
        lines = Lines(text)
        assert obscurer.document == hidden_by_definition(text, reserved, 0, len(text))
        for _ in range(12):
            start = chance.randint(0, len(text))
            end = chance.randint(start, len(text))
            stretch = obscurer.of(start, end)
            assert stretch.text == hidden_by_definition(text, reserved, start, end)
            assert stretch.text == stretch_text(
                obscurer.document,
                stretch.start,
                stretch.end,
                stretch.dropped_after_first,
                stretch.dropped_at_end,
            )
            # Every line keeps its number: as many line ends as in the file.
            assert stretch.text.count("\n") == text.count("\n", start, end)
            first, last = lines.of(start, end)
            assert first == text.count("\n", 0, start) + 1
            assert last == (text.count("\n", 0, end - 1) + 1 if end > start else first)
            cut_start = any(r.start < start < r.end for r in reserved)
            cut_end = any(r.start < end < r.end for r in reserved)
            if start < end and not cut_start:
                assert stretch.start == len(
                    hidden_by_definition(text, reserved, 0, start)
                )
            if start < end and not cut_end:
                assert stretch.end == len(hidden_by_definition(text, reserved, 0, end))


def test_placeholders_of_a_text_are_found_by_their_form() -> None:
    """Also one a document wrote itself: the model cannot tell it from a real one."""
    first = "\u2039reserved: secret value #1\u203a"
    second = "\u2039reserved: prompt delimiter #12\u203a"
    text = f"password = {first}\n{second}\nnot one: \u2039reserved\u203a \u2039quoted\u203a #3"

    found = placeholders_in(text)

    assert [text[start:end] for start, end in found] == [first, second]
