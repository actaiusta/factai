"""`factai why`: what a finding stands on, one of its anchors, where a claim comes from,
what an observation did."""

import json
import re
from typing import Any

FILES = {
    "src/app.py": "def run():\n    return 1\n\n\ndef stop():\n    return 1\n",
    "docs/guide.md": "# Guide\n\nThe cache is cleared on every restart.\n",
}
RUN = {
    "statement": "run is defined.",
    "consequence": "It can be called.",
    "citations": [{"quote": "def run():", "reading": "R1"}],
}
CACHE = {
    "statement": "The cache is cleared on every restart.",
    "citations": [{"quote": "The cache is cleared on every restart."}],
    "pertinence": "answers",
}
FINGERPRINT = r"fp [0-9a-f]{12}"


def asked(factai: Any, question: str, start: str, *claims: object) -> Any:
    ran = factai(
        "ask",
        question,
        "--from",
        start,
        "--format",
        "json",
        environment=factai.model_environment,
        replies=[factai.answer(*claims)],
    )
    return json.loads(ran.out)


def two_supports(factai: Any, checkout: Any) -> tuple[str, str, str]:
    """A finding of two observations: the one that read the whole file decays."""
    whole = asked(factai, "What is in app?", "app.py", RUN)
    one = asked(factai, "Is run there?", "app.py::run", RUN)
    checkout.write(
        "src/app.py", "def run():\n    return 1\n\n\ndef stop():\n    return 2\n"
    )
    finding = whole["findings"][0]["id"]
    assert one["findings"][0]["id"] == finding
    return finding, one["observation"]["id"], whole["observation"]["id"]


def short(name: str, lines: list[str]) -> str:
    """The name as the console writes it: the shortest start that names it."""
    found = re.search(rf"\b({re.escape(name[:6])}[0-9a-f]*)\b", "\n".join(lines))
    assert found is not None
    return found.group(1)


def test_finding_shows_each_observation_that_supports_it_valid_ones_first(
    indexing: Any, factai: Any, checkout: Any
) -> None:
    indexing(FILES)
    finding, valid, decayed = two_supports(factai, checkout)

    ran = factai("why", finding[:6])

    lines = ran.out.splitlines()
    first, second = short(valid, lines), short(decayed, lines)
    assert lines[:4] == [
        f"[{short(finding, lines)}] reading",
        "    run is defined.",
        "    ↳ src/app.py:1   def run():",
        f"Supports   2 · {first} observation valid · {second} observation decayed",
    ]
    assert lines[4] == ""
    assert (
        lines[5]
        == f"Observation {first} · 2026-11-14 09:30 UTC · observation valid · complete"
    )
    assert re.fullmatch(r"State      [0-9a-f]{12}", lines[6])
    assert lines[7:12] == [
        "Lens       investigate 0.1.0 · local:test-model",
        "Question   Is run there?",
        "From       src/app.py::run",
        f"Claim      A-{first[2:]}.1",
        "           → (model, not verified) It can be called.",
    ]
    assert re.fullmatch(
        rf"Readings   R1  src/app\.py::run   [0-9,]+ tokens   {FINGERPRINT}", lines[12]
    )
    assert re.fullmatch(r"Reply      [0-9,]+ bytes kept", lines[13])
    assert lines[14] == ""
    assert lines[15] == (
        f"Observation {second} · 2026-11-14 09:30 UTC · observation decayed · complete"
    )
    assert (
        "           → (model, not verified · observation decayed) It can be called."
        in lines
    )
    assert (ran.code, ran.err) == (0, "")


def test_with_text_every_reading_and_the_reply_follow_indented(
    indexing: Any, factai: Any
) -> None:
    indexing(FILES)
    observation = asked(factai, "Is run there?", "app.py::run", RUN)["observation"][
        "id"
    ]

    lines = factai("why", observation, "--text").out.splitlines()

    reading = lines.index("R1 src/app.py::run · text kept, redacted")
    assert lines[reading + 1 : reading + 3] == ["    def run():", "        return 1"]
    reply = lines.index("reply · text kept")
    assert lines[reply + 1].startswith('    {"answer":')
    # Text of the corpus and of the model never starts a line.
    shown = lines[reading + 1 : reading + 3] + [lines[reply + 1]]
    assert all(line.startswith("    ") for line in shown)


def test_without_text_no_text_is_written(indexing: Any, factai: Any) -> None:
    indexing(FILES)
    observation = asked(factai, "Is run there?", "app.py::run", RUN)["observation"][
        "id"
    ]

    console = factai("why", observation).out
    written = json.loads(factai("why", observation, "--format", "json").out)

    assert "return 1" not in console
    (shown,) = written["data"]["observations"]
    assert [reading["text"] for reading in shown["readings"]] == [None]
    assert shown["reply"]["text"] is None


def test_claim_shows_its_citations_with_their_outcome_and_its_needs(
    indexing: Any, factai: Any
) -> None:
    indexing(FILES)
    answered = asked(factai, "What is in app?", "app.py", RUN, CACHE)
    observation = answered["observation"]["id"]

    lines = factai("why", f"A-{observation[2:8]}.2").out.splitlines()

    name = short(observation, lines)
    assert lines[:4] == [
        f"A-{name[2:]}.2 · pending · answers",
        "    The cache is cleared on every restart.",
        (
            'Citations  1  {"quote":"The cache is cleared on every restart."}'
            " · hint absent · show docs/guide.md::guide"
        ),
        lines[3],
    ]
    assert re.fullmatch(
        r"Needs      show docs/guide\.md::guide · ~[0-9,]+ tokens", lines[3]
    )
    assert lines[4:6] == [
        "",
        f"Observation {name} · 2026-11-14 09:30 UTC · observation valid · complete",
    ]
    assert not any(line.startswith("Claim") for line in lines)


def test_anchored_claim_names_its_finding_and_where_it_is_anchored(
    indexing: Any, factai: Any
) -> None:
    indexing(FILES)
    answered = asked(factai, "What is in app?", "app.py", RUN)
    observation, finding = answered["observation"]["id"], answered["findings"][0]["id"]

    lines = factai("why", f"A-{observation[2:]}.1").out.splitlines()

    assert lines[0] == f"A-{short(observation, lines)[2:]}.1 · anchored"
    assert lines[3] == (
        'Citations  1  {"quote":"def run():","reading":"R1"} · hint valid'
        " · anchored src/app.py:1"
    )
    assert lines[4] == f"Finding    {short(finding, lines)}"


def test_observation_shows_its_steps_coverage_and_claims(
    indexing: Any, factai: Any
) -> None:
    indexing(FILES)
    answered = asked(factai, "What is in app?", "app.py", RUN, CACHE)
    observation = answered["observation"]["id"]

    lines = factai("why", observation[:6]).out.splitlines()

    name = short(observation, lines)
    assert (
        lines[0]
        == f"Observation {name} · 2026-11-14 09:30 UTC · observation valid · complete"
    )
    assert re.fullmatch(r"Steps      R1  src/app\.py  [0-9,]+ tokens", lines[5])
    assert re.fullmatch(
        rf"Readings   R1  src/app\.py   [0-9,]+ tokens   {FINGERPRINT}", lines[6]
    )
    assert lines[8:] == [
        "Coverage   1 of 1 starting point read · 3 units read in full · 2 never shown",
        (
            f"Claims     A-{name[2:]}.1 anchored · {short(answered['findings'][0]['id'], lines)}"
            '  "run is defined."'
        ),
        f'           A-{name[2:]}.2 pending · show  "The cache is cleared on every restart."',
    ]


def test_json_of_each_form(indexing: Any, factai: Any, checkout: Any) -> None:
    indexing(FILES)
    finding, valid, decayed = two_supports(factai, checkout)

    of_finding = json.loads(factai("why", finding, "--format", "json", "--text").out)
    of_claim = json.loads(factai("why", f"A-{valid[2:]}.1", "--format", "json").out)
    of_observation = json.loads(factai("why", valid, "--format", "json").out)

    assert of_finding["command"] == "why"
    assert [one["id"] for one in of_finding["findings"]] == [finding]
    observations = of_finding["data"]["observations"]
    assert [(one["id"], one["valid"]) for one in observations] == [
        (valid, True),
        (decayed, False),
    ]
    assert observations[0]["claim"]["id"] == f"A-{valid[2:]}.1"
    assert observations[0]["readings"][0]["text"].startswith("def run():\n    return 1")
    assert observations[0]["reply"]["bytes"] == len(
        observations[0]["reply"]["text"].encode()
    )
    assert of_claim["findings"] == []
    assert [one["id"] for one in of_claim["pending"]] == [f"A-{valid[2:]}.1"]
    assert "claim" not in of_claim["data"]["observations"][0]
    (shown,) = of_observation["data"]["observations"]
    assert [step["outcome"] for step in shown["steps"]] == ["read"]
    # The unit read, and none around it.
    assert shown["coverage"]["read"] == 1
    assert [one["id"] for one in shown["claims"]] == [f"A-{valid[2:]}.1"]


# Eight lines before the method, so that its numbers have one and two digits.
ANCHORED = {
    "src/app.py": "\n" * 6 + "class Session:\n\n    def send(self):\n        return 1\n"
}
ANCHORS_WHY = (
    "factai: why takes a finding, an anchor of a finding, a claim or an observation,"
    " such as F-abfe or F-abfe#2."
)


def anchored_twice(indexing: Any) -> str:
    corpus = indexing(ANCHORED)
    claim = {
        "statement": "send returns one.",
        "citations": [{"quote": "return 1"}, {"quote": "def send(self):"}],
    }
    observed, _ = corpus.observe("What?", ["main:src/app.py"], [indexing.answer(claim)])
    _, anchored = corpus.accumulate(observed)
    (finding,) = anchored.findings
    return finding.id


def test_anchor_has_its_fields_the_quote_and_the_text_the_model_saw(
    indexing: Any, factai: Any
) -> None:
    finding = anchored_twice(indexing)

    header, quote, *text = factai("why", f"{finding}#2").out.splitlines()
    envelope = json.loads(factai("why", f"{finding}#2", "--format", "json").out)

    fields = header.split(" · ")
    assert fields[:3] == [f"{finding}#2", "src/app.py::Session.send", "lines 10"]
    assert fields[3].startswith("state ") and fields[4] == "reading R1"
    assert quote == "Quote      return 1"
    assert text == ["  10  return 1"]
    assert (envelope["command"], envelope["findings"], envelope["pending"]) == (
        "why",
        [],
        [],
    )
    assert list(envelope["data"]) == ["anchor"]
    assert envelope["data"]["anchor"]["finding"] == finding
    assert envelope["data"]["anchor"]["number"] == 2
    assert envelope["data"]["anchor"]["text"] == "return 1"


def test_anchor_beyond_the_last_says_how_many_there_are(
    indexing: Any, factai: Any
) -> None:
    finding = anchored_twice(indexing)

    ran = factai("why", f"{finding[:6]}#3")

    assert (ran.code, ran.out) == (1, "")
    assert ran.err.splitlines() == [
        "factai: the finding has 2 anchors.",
        "Write a number from 1 to 2 after #.",
    ]


def test_why_is_the_same_twice(indexing: Any, factai: Any, checkout: Any) -> None:
    indexing(FILES)
    finding, _, _ = two_supports(factai, checkout)

    first = factai("why", finding, "--text").out

    assert first.startswith("[F-")
    assert factai("why", finding, "--text").out == first


def test_model_text_does_not_drive_the_terminal(indexing: Any, factai: Any) -> None:
    indexing(FILES)
    claim = {**RUN, "consequence": "It \x1b]0;title\x07runs."}
    finding = asked(factai, "Is run there?", "app.py::run", claim)["findings"][0]["id"]

    ran = factai("why", finding, "--text", terminal=True)

    assert "\x1b]0;" not in ran.out
    assert "\\x1b]0;title\\x07" in ran.out


def test_a_name_unknown_or_not_a_name(indexing: Any, factai: Any) -> None:
    indexing(FILES)

    unknown = factai("why", "F-0000")
    not_a_name = factai("why", "src/app.py")

    assert (unknown.code, unknown.err.splitlines()[0]) == (
        1,
        "factai: no name of the archive starts so.",
    )
    assert (not_a_name.code, not_a_name.err.splitlines()[0]) == (1, ANCHORS_WHY)


def test_decayed_finding_says_why_and_whether_its_citations_are_in_place(
    indexing: Any, factai: Any, checkout: Any
) -> None:
    indexing(FILES)
    finding = asked(factai, "What is in app?", "app.py", RUN)["findings"][0]["id"]
    checkout.write(
        "src/app.py", "def run():\n    return 1\n\n\ndef stop():\n    return 2\n"
    )

    lines = factai("why", finding).out.splitlines()

    assert "    changed: src/app.py · citations in place" in lines
