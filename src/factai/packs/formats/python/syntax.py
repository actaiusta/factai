"""The syntax tree of a Python document."""

import ast
import warnings

from ...api import ParseRefused


def module_of(text: str) -> ast.Module:
    """Return the syntax tree of a text, or raise ParseRefused."""
    try:
        with warnings.catch_warnings():
            # A warning of the parser quotes the document, and would reach the terminal.
            warnings.simplefilter("ignore")
            return ast.parse(text)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        # The last two are how the parser gives up on expressions nested too deep;
        # ValueError is a null byte for the first releases of Python 3.11.
        # Not chained: the error of the parser carries the line it stopped at.
        raise ParseRefused from None
