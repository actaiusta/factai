"""The `factai-dev` program the development environment installs, run as a developer runs it."""

import subprocess
import sys
from importlib import metadata
from pathlib import Path
from typing import Any


def test_installed_factai_dev_names_its_commands(checkout: Any, tmp_path: Path) -> None:
    (entry,) = metadata.entry_points(group="console_scripts", name="factai-dev")
    program = Path(sys.executable).parent / entry.name

    done = subprocess.run(  # noqa: S603 - the program the development environment installs
        [program],
        env={**checkout.environment, "XDG_DATA_HOME": str(checkout.data)},
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )

    assert done.returncode == 1
    assert done.stderr.startswith("factai: the commands are replay.\n")
