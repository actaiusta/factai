"""Text an observation kept with earlier protection rules: no command writes it."""

import json
from typing import Any

import pytest

TOKEN = "ghp_" + "a1B2c3D4e5F6g7H8i9J0" + "k1L2m3N4o5P6q7R8"
PLACEHOLDER = "‹reserved: known token #1›"
WITHHELD = "(text withheld: recorded with earlier protection rules)"
SETTINGS = "main:src/settings.py"
ANCHOR = [
    "kind",
    "source",
    "state",
    "unit",
    "interval",
    "lines",
    "quote",
    "text",
    "reading",
    "notes",
    "control",
]
FILES = {"src/settings.py": f'API_KEY = "{TOKEN}"\nTIMEOUT = 30\n'}
# What a model writes after it was sent the key: rules of an earlier version did not hide it.
REPLY = json.dumps(
    {
        "answer": {
            "claims": [
                {
                    "statement": f"The key is {TOKEN}.",
                    "consequence": f"Rotate {TOKEN}.",
                    "citations": [
                        {"quote": f'API_KEY = "{PLACEHOLDER}"'},
                        {"quote": "TIMEOUT = 30"},
                    ],
                },
                {
                    "statement": f"Written as {TOKEN}.",
                    "citations": [{"quote": "nowhere"}],
                },
                {"note": TOKEN},
            ]
        }
    }
)


def kept_in_clear_by_earlier_rules(indexing: Any) -> str:
    """An observation whose kept texts hold the key, as rules that did not hide it gave."""
    corpus = indexing(FILES)
    observed, _ = corpus.observe("What is the key?", [SETTINGS], [REPLY])
    observation, _ = corpus.accumulate(observed)
    archive = corpus.archive
    with archive.database.reading() as connection:
        (current,) = connection.execute(
            "SELECT fingerprint FROM readings WHERE observation = ?", (observation.id,)
        ).fetchone()
    earlier = archive.texts.add(archive.texts.read(current).replace(PLACEHOLDER, TOKEN))
    with archive.database.transaction() as connection:
        for table, column in (("findings", "anchors"), ("claims", "citations")):
            connection.execute(
                f"UPDATE {table} SET {column} = replace({column}, ?, ?)",  # noqa: S608
                (PLACEHOLDER, TOKEN),
            )
        connection.execute(
            "UPDATE readings SET fingerprint = ?, rules_fingerprint = 'earlier',"
            " document_fingerprint = 'earlier', map = '[]' WHERE observation = ?",
            (earlier, observation.id),
        )
        connection.execute(
            "UPDATE record_steps SET parts = replace(parts, ?, ?) WHERE observation = ?",
            (current, earlier, observation.id),
        )
        connection.execute("DELETE FROM validity")
    return observation.id


@pytest.mark.parametrize(
    "arguments",
    [
        ("findings", "--decayed"),
        ("findings", "--pending", "--all"),
        ("why", "F-{finding}#1"),
        ("why", "F-{finding}#2"),
    ],
)
def test_console_writes_the_withheld_sentence_in_place_of_the_text(
    indexing: Any, factai: Any, arguments: tuple[str, ...]
) -> None:
    kept_in_clear_by_earlier_rules(indexing)
    finding = json.loads(factai("findings", "--decayed", "--format", "json").out)[
        "findings"
    ][0]["id"][2:]

    ran = factai(*(one.format(finding=finding) for one in arguments))

    assert ran.code == 0
    assert TOKEN not in ran.out + ran.err
    assert WITHHELD in ran.out


@pytest.mark.parametrize(
    "arguments",
    [
        ("findings", "--decayed"),
        ("findings", "--pending", "--all"),
        ("why", "F-{finding}#1"),
    ],
)
def test_json_has_null_and_says_why_in_place_of_the_text(
    indexing: Any, factai: Any, arguments: tuple[str, ...]
) -> None:
    kept_in_clear_by_earlier_rules(indexing)
    finding = json.loads(factai("findings", "--decayed", "--format", "json").out)[
        "findings"
    ][0]["id"][2:]

    ran = factai(
        *(one.format(finding=finding) for one in arguments), "--format", "json"
    )

    assert ran.code == 0
    assert TOKEN not in ran.out
    envelope = json.loads(ran.out)
    withheld = [
        one
        for one in (
            *envelope["findings"],
            *envelope["pending"],
            *envelope["unreadable"],
            *(envelope["data"] or {}).values(),
        )
        if isinstance(one, dict) and one.get("withheld") == "protection"
    ]
    assert withheld
    for one in withheld:
        texts = ("statement", "consequence", "citations", "text", "quote")
        assert all(one[name] is None for name in texts if name in one)
    if arguments[0] == "why":
        # An anchor held back has the fields of every anchor: the form does not change.
        assert list(envelope["data"]["anchor"]) == [
            "finding",
            "number",
            *ANCHOR,
            "withheld",
        ]


@pytest.mark.parametrize("form", ["finding", "claim", "observation"])
def test_why_withholds_every_kept_text_even_with_text(
    indexing: Any, factai: Any, form: str
) -> None:
    observation = kept_in_clear_by_earlier_rules(indexing)
    finding = json.loads(factai("findings", "--decayed", "--format", "json").out)[
        "findings"
    ][0]["id"]
    name = {
        "finding": finding,
        "claim": f"A-{observation[2:]}.1",
        "observation": observation,
    }[form]

    shown = factai("why", name, "--text")
    written = factai("why", name, "--text", "--format", "json")

    assert (shown.code, written.code) == (0, 0)
    assert TOKEN not in shown.out + shown.err + written.out
    assert WITHHELD in shown.out
    (kept,) = json.loads(written.out)["data"]["observations"]
    assert [reading["text"] for reading in kept["readings"]] == [None]
    assert all(reading["withheld"] == "protection" for reading in kept["readings"])
    assert (kept["reply"]["text"], kept["reply"]["withheld"]) == (None, "protection")


def test_why_says_a_text_is_withheld_even_when_texts_are_not_asked_for(
    indexing: Any, factai: Any
) -> None:
    observation = kept_in_clear_by_earlier_rules(indexing)

    written = json.loads(factai("why", observation, "--format", "json").out)

    (kept,) = written["data"]["observations"]
    assert kept["readings"][0]["withheld"] == "protection"
    assert kept["reply"]["withheld"] == "protection"


def test_citations_kept_with_earlier_rules_are_not_in_place_and_say_nothing_of_the_text(
    indexing: Any, factai: Any
) -> None:
    kept_in_clear_by_earlier_rules(indexing)

    status = factai("status", "--format", "json").out
    findings = factai("findings", "--decayed", "--format", "json").out

    # The key the anchor kept is no longer the text of the state, where it is hidden.
    assert [one["cited_in_place"] for one in json.loads(status)["data"]["decayed"]] == [
        False
    ]
    assert json.loads(findings)["findings"][0]["cited_in_place"] is False
    assert TOKEN not in status + findings
