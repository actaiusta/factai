"""What the tests of the configuration share: the home folder of a user."""

from pathlib import Path

import pytest


@pytest.fixture
def home(tmp_path: Path) -> Path:
    folder = tmp_path / "home" / "anna"
    folder.mkdir(parents=True)
    return folder
