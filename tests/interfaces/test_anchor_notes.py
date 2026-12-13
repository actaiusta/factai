"""The notes of an anchor: on their own line, so they move no quoted text."""

from typing import Any

FILES = {
    "docs/guide.md": "# Guide\n\nThe key is read from TILL_API_KEY.\n",
    "src/till/config.py": (
        'import os\n\nFALLBACK_API_KEY = "k8Hq2Zp9Lm4Xw7Rt3Vb6"\n\n\ndef key():\n'
        '    return os.environ.get("TILL_API_KEY", FALLBACK_API_KEY)\n'
    ),
}
HIDDEN = 'FALLBACK_API_KEY = "‹reserved: secret value #1›"'
RETURN = 'return os.environ.get("TILL_API_KEY", FALLBACK_API_KEY)'
GUIDE = "The key is read from TILL_API_KEY."


def asked(factai: Any, *citations: dict[str, str]) -> list[str]:
    claim = {
        "statement": "config.py holds a fallback API key.",
        "pertinence": "answers",
        "citations": list(citations),
    }
    guide = {
        "statement": "The guide names the variable.",
        "citations": [{"quote": GUIDE}],
    }
    ran = factai(
        "ask",
        "Where does till take its key?",
        "--from",
        "guide.md",
        "--from",
        "config.py",
        environment=factai.model_environment,
        replies=[factai.answer(guide, claim)],
    )
    assert ran.code == 0, ran.err
    return ran.out.splitlines()


def test_a_note_is_a_line_under_its_anchor_at_the_column_of_the_text(
    indexing: Any, factai: Any
) -> None:
    indexing(FILES)

    lines = asked(factai, {"quote": HIDDEN}, {"quote": RETURN})

    # The quoted text of every anchor starts three spaces after the longest place.
    assert "    ↳ docs/guide.md:3        " + GUIDE in lines
    start = lines.index("    ↳ src/till/config.py:3   " + HIDDEN)
    assert lines[start + 1 : start + 3] == [
        " " * 29 + "(reserved text: not seen by the model)",
        "    ↳ src/till/config.py:7   " + RETURN,
    ]


def test_two_notes_share_one_line(indexing: Any, factai: Any) -> None:
    indexing(FILES)

    # Said to be in the first reading, the guide, and found only in the second.
    lines = asked(factai, {"quote": HIDDEN, "reading": "R1"}, {"quote": RETURN})

    start = lines.index("    ↳ src/till/config.py:3   " + HIDDEN)
    assert lines[start + 1] == (
        " " * 29 + "(reserved text: not seen by the model · cited from another reading)"
    )


def test_findings_writes_the_notes_as_ask_does(indexing: Any, factai: Any) -> None:
    indexing(FILES)
    asked(factai, {"quote": HIDDEN}, {"quote": RETURN})

    lines = factai("findings", "--last").out.splitlines()

    start = lines.index("    ↳ src/till/config.py:3   " + HIDDEN)
    assert lines[start + 1] == " " * 29 + "(reserved text: not seen by the model)"
