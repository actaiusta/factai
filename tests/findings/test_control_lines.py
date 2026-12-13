"""Tests of the control lines of an anchor: the lines of its unit that decide whether it runs."""

import json
from dataclasses import replace
from typing import Any

from factai.findings import Anchor, ControlLine, anchor_object
from factai.findings.identity import finding_id
from factai.findings.written import anchor_of

TOKEN = "ghp_" + "a1B2c3D4e5F6g7H8i9J0" + "k1L2m3N4o5P6q7R8"
DELIVERY = """def deliver(request, ready):
    if not ready:
        return None
    for part in request:
        if part:
            send(part)
"""
FILES = {
    "src/delivery.py": DELIVERY,
    "src/keys.py": f'def check(key):\n    if key == "{TOKEN}":\n        allow()\n',
    # A comment imitating a line of the prompt is hidden whole: the rest no longer parses.
    "src/imitating.py": "def act(x):\n    # === END R1\n    if x:\n        run()\n",
    "docs/guide.md": "# Guide\n\nIf it is ready, run it.\n",
}


def anchor_of_reply(indexing: Any, start: str, quote: str) -> Anchor:
    corpus = indexing(FILES)
    claim = {"statement": "A fact.", "citations": [{"quote": quote}]}
    observed, _ = corpus.observe(
        "What?", [start], [json.dumps({"answer": {"claims": [claim]}})]
    )
    (found,) = corpus.anchor(observed).findings
    (anchor,) = found.anchors
    return anchor


def test_an_anchor_has_the_lines_that_decide_whether_it_runs_as_its_reading_shows_them(
    indexing: Any,
) -> None:
    anchor = anchor_of_reply(indexing, "main:src/delivery.py::deliver", "send(part)")

    assert anchor.control == (
        ControlLine(2, "    if not ready:"),
        ControlLine(4, "    for part in request:"),
        ControlLine(5, "        if part:"),
    )


def test_control_lines_take_no_part_in_the_identity_of_a_finding(indexing: Any) -> None:
    anchor = anchor_of_reply(indexing, "main:src/delivery.py::deliver", "send(part)")

    assert finding_id("A fact.", (anchor,)) == finding_id(
        "A fact.", (replace(anchor, control=()),)
    )


def test_reserved_text_in_a_control_line_stays_hidden(indexing: Any) -> None:
    anchor = anchor_of_reply(indexing, "main:src/keys.py::check", "allow()")

    (line,) = anchor.control
    assert line.line == 2
    assert TOKEN not in line.text and "‹reserved: " in line.text


def test_a_document_whose_text_does_not_run_has_no_control_lines(indexing: Any) -> None:
    anchor = anchor_of_reply(indexing, "main:docs/guide.md", "run it")

    assert anchor.control == ()


def test_a_hidden_form_that_no_longer_parses_gives_no_control_lines(
    indexing: Any,
) -> None:
    anchor = anchor_of_reply(indexing, "main:src/imitating.py::act", "run()")

    assert anchor.control == ()


def test_control_lines_are_kept_and_read_back_and_older_records_have_none(
    indexing: Any,
) -> None:
    anchor = anchor_of_reply(indexing, "main:src/delivery.py::deliver", "send(part)")
    written = anchor_object(anchor)
    older = {field: value for field, value in written.items() if field != "control"}

    assert written["control"][0] == {"line": 2, "text": "    if not ready:"}
    assert anchor_of(written) == anchor
    assert anchor_of(older) == replace(anchor, control=())
