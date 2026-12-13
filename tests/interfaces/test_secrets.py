"""No output, record or log of a command holds a secret of the corpus or the key of a provider."""

from pathlib import Path
from typing import Any

import pytest

from factai import knowledge

TOKEN = "ghp_" + "a1B2c3D4e5F6g7H8i9J0" + "k1L2m3N4o5P6q7R8"
KEY = "sk-ant-api03-" + "PLANTED-KEY-" * 3
FILES = {
    # A line Python cannot parse, and a value with an escape it warns about: both
    # make a library repeat the line it was reading.
    "src/broken.py": f'def broken(:\n    token = "{TOKEN}"\n',
    "src/escape.py": f'PATTERN = "\\d+{TOKEN}"\n',
    "docs/setup.md": f"# Setup\n\nThe token is {TOKEN}.\n",
}
ENVIRONMENT = {"ANTHROPIC_API_KEY": KEY, "FACTAI_MODEL_KEY_ENV": "ANTHROPIC_API_KEY"}


def everything_written(ran: Any, log: Path, corpus: Any) -> str:
    return ran.out + ran.err + log.read_text() + corpus.kept().decode("latin-1")


@pytest.mark.parametrize("output", ["console", "json"])
def test_status_with_the_whole_log_writes_no_secret_and_no_key(
    indexing: Any, factai: Any, tmp_path: Path, output: str
) -> None:
    corpus = indexing(FILES)
    log = tmp_path / "factai.log"

    ran = factai(
        "status", "-vv", "--log", str(log), "--format", output, environment=ENVIRONMENT
    )

    assert ran.code == 0
    written = everything_written(ran, log, corpus)
    assert TOKEN not in written
    assert KEY not in written


def test_unexpected_condition_writes_its_place_and_not_the_text_it_held(
    indexing: Any, factai: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    corpus = indexing(FILES)
    log = tmp_path / "factai.log"

    def failing(*arguments: object) -> object:
        held = f"the line was: token = {TOKEN}"
        raise ValueError(held)

    monkeypatch.setattr(knowledge, "known_findings", failing)

    ran = factai("status", "-vv", "--log", str(log), environment=ENVIRONMENT)

    assert ran.code == 1
    assert "internal error" in ran.err
    assert "ValueError" in log.read_text()
    # The place is in the code of factai: the function of the test is not shown.
    assert "factai/interfaces/operations/status.py" in log.read_text()
    assert "failing" not in log.read_text()
    written = everything_written(ran, log, corpus)
    assert TOKEN not in written
    assert KEY not in written
