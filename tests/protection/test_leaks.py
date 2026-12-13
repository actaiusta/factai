"""No text the detection reserves leaves factai: not to the model, the archive, the outputs or the log."""

import json
from pathlib import Path
from typing import Any

import pytest

from factai import knowledge
from factai.packs import detect

KEY = "sk-ant-api03-" + "PLANTED-KEY-" * 3
# A key of a provider in the environment: no command writes it either.
KEY_ENVIRONMENT = {
    "ANTHROPIC_API_KEY": KEY,
    "FACTAI_MODEL_KEY_ENV": "ANTHROPIC_API_KEY",
}
# Shorter reserved texts, such as a word after `Password:`, occur in other text by chance.
SHORTEST_SEARCHED = 12
MOST_STARTING_POINTS = 20


@pytest.fixture
def repository(checkout: Any, planted: Any) -> dict[str, str]:
    files = {
        **planted.files,
        "docs/resembling.md": "\n\n".join(planted.resembling) + "\n",
    }
    for path, text in files.items():
        checkout.write(path, text)
    checkout.commit()
    return files


def searched(files: dict[str, str]) -> set[str]:
    """Every line of every reserved text long enough to be told apart, and the key."""
    reserved = {
        line
        for text in files.values()
        for found in detect(text)
        for line in text[found.start : found.end].splitlines()
        if len(line) >= SHORTEST_SEARCHED
    }
    return reserved | {KEY}


def found_in(needles: set[str], *written: str | bytes) -> list[str]:
    haystack = [
        one if isinstance(one, str) else one.decode("latin-1") for one in written
    ]
    return sorted(
        needle for needle in needles if any(needle in one for one in haystack)
    )


def test_no_reserved_text_leaves_with_status_show_and_ask(
    checkout: Any, factai: Any, tmp_path: Path, repository: dict[str, str]
) -> None:
    log = tmp_path / "factai.log"
    environment = {**factai.model_environment, **KEY_ENVIRONMENT}
    logged = ("-vv", "--log", str(log))
    written = []

    for output in ("console", "json"):
        written.append(
            factai("status", *logged, "--format", output, environment=environment)
        )
    rows = json.loads(factai("map", "--depth", "9", "--all", "--format", "json").out)
    units = [row["key"] for row in rows["data"]["rows"] if row["documents"] is None]
    for key in units:
        for output in ("console", "json"):
            written.append(
                factai(
                    "show", key, *logged, "--format", output, environment=environment
                )
            )
    documents = sorted(repository)
    prompts = []
    for first in range(0, len(documents), MOST_STARTING_POINTS):
        provider = factai.scripted([factai.answer()])
        starting = documents[first : first + MOST_STARTING_POINTS]
        written.append(
            factai(
                "ask",
                "What does this repository hold?",
                *(option for path in starting for option in ("--from", path)),
                *logged,
                environment=environment,
                provider=provider,
            )
        )
        prompts.extend(
            message.content for one in provider.requests for message in one.messages
        )

    assert all(ran.code == 0 for ran in written)
    # Every document has at least its root, and the readings sent held placeholders.
    assert len(units) >= len(repository)
    assert any("\u2039reserved:" in prompt for prompt in prompts)
    outputs = [text for ran in written for text in (ran.out, ran.err)]
    assert (
        found_in(
            searched(repository),
            *outputs,
            *prompts,
            log.read_text(),
            checkout.kept_bytes(),
        )
        == []
    )


def test_unexpected_condition_writes_its_place_and_not_the_text_it_held(
    checkout: Any,
    factai: Any,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    repository: dict[str, str],
) -> None:
    log = tmp_path / "factai.log"
    secrets = searched(repository)

    def failing(*arguments: object) -> object:
        held = f"the line was: token = {min(secrets)}"
        raise ValueError(held)

    monkeypatch.setattr(knowledge, "known_findings", failing)

    ran = factai("status", "-vv", "--log", str(log), environment=KEY_ENVIRONMENT)

    assert ran.code == 1
    assert "internal error" in ran.err
    assert "ValueError" in log.read_text()
    # The place is in the code of factai: the function of the test is not shown.
    assert "factai/interfaces/operations/status.py" in log.read_text()
    assert "failing" not in log.read_text()
    assert (
        found_in(secrets, ran.out, ran.err, log.read_text(), checkout.kept_bytes())
        == []
    )
