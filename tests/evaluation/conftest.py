"""What the tests of the evaluation share: the corpora built in the folder of the evaluation."""

import importlib.util
import shutil
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

CORPORA = Path(__file__).parents[2] / "eval" / "corpora"


def _builder() -> ModuleType:
    """The script that builds the corpora, loaded from its file: it is not a module of factai."""
    spec = importlib.util.spec_from_file_location("build_corpora", CORPORA / "build.py")
    assert spec is not None and spec.loader is not None
    builder = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(builder)
    return builder


@dataclass(frozen=True)
class Built:
    """A corpus of the evaluation in the repository of the test, one commit for each state."""

    name: str
    checkout: Any
    states: tuple[str, ...]


@pytest.fixture(
    params=sorted(
        one.name
        for one in CORPORA.iterdir()
        if one.is_dir() and not one.name.startswith(("_", "."))
    )
)
def built(request: pytest.FixtureRequest, checkout: Any) -> Built:
    builder = _builder()
    folder = CORPORA / request.param
    commits = []
    for state in sorted(
        one for one in folder.iterdir() if one.name.startswith("state-")
    ):
        for old in checkout.root.iterdir():
            if old.name != ".git":
                shutil.rmtree(old) if old.is_dir() else old.unlink()
        shutil.copytree(state, checkout.root, dirs_exist_ok=True)
        builder.extras(request.param, checkout.root)
        commits.append(checkout.commit())
    return Built(request.param, checkout, tuple(commits))
