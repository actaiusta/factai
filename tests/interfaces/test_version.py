"""`factai --version`: the version installed, anywhere."""

from pathlib import Path
from typing import Any

from factai.interfaces import Surroundings


def test_version_is_written_outside_a_repository_too(
    factai: Any, tmp_path: Path
) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()

    ran = factai("--version", folder=outside)

    assert (ran.code, ran.out, ran.err) == (0, "factai 0.1.0\n", "")


def test_version_comes_before_the_command_it_precedes(factai: Any) -> None:
    ran = factai("--version", "status")

    assert (ran.code, ran.out) == (0, "factai 0.1.0\n")


def test_version_after_a_command_is_an_option_it_does_not_have(factai: Any) -> None:
    ran = factai("status", "--version")

    assert ran.code == 1
    assert ran.out == ""


def test_the_version_is_that_of_the_installed_package() -> None:
    from importlib import metadata

    assert Surroundings.of_this_process().version == metadata.version("factai")
