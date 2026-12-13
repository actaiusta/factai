"""The tools for whoever develops factai: never published, and nothing of factai uses them."""

from factai.interfaces.cli import main as _main

from .program import PROGRAM


def main() -> None:
    _main(PROGRAM)


__all__ = ["PROGRAM", "main"]
