"""Control lines in what factai writes: marked as shown with an anchor, never as cited."""

import json
import re
from typing import Any

DELIVERY = """def deliver(request, ready):
    if not ready:
        return None
    for part in request:
        if part:
            send(part)
"""
CLAIM = {
    "statement": "deliver sends each part that is not empty, when ready.",
    "citations": [{"quote": "send(part)"}],
}
FINDING = re.compile(r"^\[(F-[0-9a-f]{4,})\]", re.MULTILINE)


def found(indexing: Any, factai: Any) -> str:
    corpus = indexing({"src/delivery.py": DELIVERY})
    made, _ = corpus.observe(
        "What does deliver send?",
        ["main:src/delivery.py::deliver"],
        [indexing.answer(CLAIM)],
    )
    corpus.accumulate(made)
    name = FINDING.search(factai("findings", "--all").out)
    assert name is not None
    return name[1]


def test_a_finding_block_names_the_control_lines_under_its_anchor(
    indexing: Any, factai: Any
) -> None:
    found(indexing, factai)

    lines = factai("findings", "--all").out.splitlines()

    start = lines.index("    ↳ src/delivery.py:6   send(part)")
    assert lines[start + 1] == " " * 26 + "(control lines 2, 4, 5)"


def test_the_anchor_shows_its_control_lines_in_place_marked_as_not_cited(
    indexing: Any, factai: Any
) -> None:
    name = found(indexing, factai)

    lines = factai("why", f"{name}#1").out.splitlines()

    start = lines.index("Control    control lines 2, 4, 5, marked ·: shown, not cited")
    assert lines[start + 1 :] == [
        "  2 ·     if not ready:",
        "  4 ·     for part in request:",
        "  5 ·         if part:",
        "  6   send(part)",
    ]


def test_json_gives_the_control_lines_of_each_anchor(
    indexing: Any, factai: Any
) -> None:
    name = found(indexing, factai)

    written = json.loads(factai("why", f"{name}#1", "--format", "json").out)

    assert written["data"]["anchor"]["control"] == [
        {"line": 2, "text": "    if not ready:"},
        {"line": 4, "text": "    for part in request:"},
        {"line": 5, "text": "        if part:"},
    ]
