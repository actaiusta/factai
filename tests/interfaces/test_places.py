"""Where an anchor is shown: in the state looked at, through a reading that still holds."""

import json
import re
from typing import Any

NOTES = "# Changelog\n\n## Fixed\n\nThe cache is cleared on restart.\n"
ABOVE = "Intro line.\n\nAnother line.\n\n"
# The same heading again: both sections take the name of their parent.
REPEATED = "# Older\n\n## Fixed\n\nOther.\n"
CLAIM = {
    "statement": "The cache is cleared on restart.",
    "citations": [{"quote": "The cache is cleared on restart."}],
}
FINDING = re.compile(r"^\[(F-[0-9a-f]{4,})\]", re.MULTILINE)


def asked(
    corpus: Any, indexing: Any, start: str = "main:docs/notes.md::changelog"
) -> Any:
    made, _ = corpus.observe("What was fixed?", [start], [indexing.answer(CLAIM)])
    observation, _ = corpus.accumulate(made)
    return observation


def test_lines_written_above_what_was_read_move_the_anchor(
    indexing: Any, factai: Any
) -> None:
    asked(indexing({"docs/notes.md": NOTES}), indexing)
    indexing({"docs/notes.md": ABOVE + NOTES})

    shown = factai("findings", "--all").out.splitlines()

    assert shown[6] == "    ↳ docs/notes.md:9   The cache is cleared on restart."
    assert "  9  The cache is cleared on restart." in factai("show", "changelog").out


def test_a_key_that_changes_inside_what_was_read_does_not_lose_the_lines(
    indexing: Any, factai: Any
) -> None:
    asked(indexing({"docs/notes.md": NOTES}), indexing)
    indexing({"docs/notes.md": ABOVE + NOTES + REPEATED})

    shown = factai("findings", "--all").out
    name = FINDING.search(shown)

    assert "    ↳ docs/notes.md:9   The cache is cleared on restart." in shown
    assert name is not None
    # The record of the anchor stays as it was made, with its state.
    assert (
        "docs/notes.md::fixed · lines 5 · state " in factai("why", f"{name[1]}#1").out
    )
    assert "    ↳ docs/notes.md:9   The cache is cleared on restart." in (
        factai("why", name[1]).out
    )


def test_the_same_claim_made_again_is_shown_at_the_same_lines(
    indexing: Any, factai: Any
) -> None:
    asked(indexing({"docs/notes.md": NOTES}), indexing)
    asked(indexing({"docs/notes.md": ABOVE + NOTES + REPEATED}), indexing)

    shown = factai("findings", "--all").out

    # Anchored to another key, it is another finding: both at the lines of the state.
    assert len(FINDING.findall(shown)) == 2
    assert shown.count("    ↳ docs/notes.md:9   The cache is cleared on restart.") == 2


def test_the_lines_come_from_a_support_that_holds(indexing: Any, factai: Any) -> None:
    corpus = indexing({"docs/notes.md": NOTES})
    # The whole document first, the section after: one finding with two supports.
    asked(corpus, indexing, "main:docs/notes.md")
    asked(corpus, indexing)
    indexing({"docs/notes.md": ABOVE + NOTES})

    shown = factai("findings", "--all").out.splitlines()

    # The first support read the document, which changed; the second still holds.
    assert len(FINDING.findall("\n".join(shown))) == 1
    assert shown[6] == "    ↳ docs/notes.md:9   The cache is cleared on restart."


def test_code_moved_down_is_shown_at_its_lines(indexing: Any, factai: Any) -> None:
    session = "class Session:\n    def send(self):\n        return 1\n"
    corpus = indexing({"src/app.py": session})
    made, _ = corpus.observe(
        "What does send return?",
        ["main:src/app.py::Session.send"],
        [
            indexing.answer(
                {"statement": "send returns one.", "citations": [{"quote": "return 1"}]}
            )
        ],
    )
    corpus.accumulate(made)
    indexing({"src/app.py": "import os\n\n\ndef close():\n    pass\n\n\n" + session})

    shown = factai("findings", "--all").out.splitlines()

    assert shown[6] == "    ↳ src/app.py:10   return 1"


def test_a_decayed_finding_shows_its_path_without_lines(
    indexing: Any, factai: Any
) -> None:
    asked(indexing({"docs/notes.md": NOTES}), indexing)
    indexing({"docs/notes.md": ABOVE + NOTES.replace("# Changelog", "# Changes")})

    shown = factai("findings", "--decayed").out.splitlines()

    assert shown[3] == "    ↳ docs/notes.md   The cache is cleared on restart."


def test_findings_are_ordered_by_where_they_are_in_the_state(
    indexing: Any, factai: Any
) -> None:
    corpus = indexing({"docs/a.md": "# Alpha\n\nalpha line.\n# Beta\n\nbeta line.\n"})
    made, _ = corpus.observe(
        "What?",
        ["main:docs/a.md::alpha", "main:docs/a.md::beta"],
        [
            indexing.answer(
                *(
                    {"statement": line, "citations": [{"quote": line}]}
                    for line in ("alpha line.", "beta line.")
                )
            )
        ],
    )
    corpus.accumulate(made)
    # The two sections swap: neither text changes.
    indexing({"docs/a.md": "# Beta\n\nbeta line.\n# Alpha\n\nalpha line.\n"})

    lines = factai("findings", "--last").out.splitlines()
    shown = [line for line in lines if "↳" in line]

    assert shown == [
        "    ↳ docs/a.md:3   beta line.",
        "    ↳ docs/a.md:6   alpha line.",
    ]


def test_json_says_where_each_anchor_is_in_the_state(
    indexing: Any, factai: Any
) -> None:
    asked(indexing({"docs/notes.md": NOTES}), indexing)
    indexing({"docs/notes.md": ABOVE + NOTES})

    (valid,) = json.loads(factai("findings", "--all", "--format", "json").out)[
        "findings"
    ]

    assert valid["places"] == [{"path": "docs/notes.md", "lines": "9"}]
    # The record keeps the lines of the state it was anchored in.
    assert valid["anchors"][0]["lines"] == "5"

    indexing({"docs/notes.md": "Other.\n"})
    (decayed,) = json.loads(factai("findings", "--decayed", "--format", "json").out)[
        "findings"
    ]

    assert decayed["places"] == [None]


def test_a_finding_asked_again_in_a_later_state_is_shown_at_its_lines(
    indexing: Any, factai: Any
) -> None:
    indexing({"docs/notes.md": NOTES})
    environment = factai.model_environment
    factai(
        "ask",
        "What was fixed?",
        "--from",
        "changelog",
        environment=environment,
        replies=[factai.answer(CLAIM)],
    )
    indexing({"docs/notes.md": ABOVE + NOTES})

    again = factai(
        "ask",
        "What was fixed?",
        "--from",
        "changelog",
        environment=environment,
        replies=[factai.answer(CLAIM)],
    )

    # The same finding: its anchors were recorded in the first state, at line 5.
    assert len(FINDING.findall(again.out)) == 1
    assert "    ↳ docs/notes.md:9   The cache is cleared on restart." in again.out
