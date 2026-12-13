"""The Python format: the definitions and assignments of a module are its units."""

import sys

from ...api import Format, Kind, Node
from . import structure
from .control import control
from .syntax import module_of

_SUBTYPES = {
    structure.ROOT: Kind.NAMESPACE,
    "class": Kind.TYPE,
    "function": Kind.CALLABLE,
    "method": Kind.CALLABLE,
    "inner_function": Kind.CALLABLE,
    "property": Kind.VALUE,
    "alias": Kind.TYPE,
    "constant": Kind.VALUE,
    "variable": Kind.VALUE,
}


def _parse(text: str) -> Node:
    return structure.tree(module_of(text), text)


PYTHON = Format(
    name="python",
    version=1,
    subtypes=_SUBTYPES,
    parse=_parse,
    extensions=frozenset({".py", ".pyi"}),
    interpreters=frozenset({"python"}),
    # The grammar is the one of the interpreter factai runs on.
    depends_on=(f"python{sys.version_info.major}.{sys.version_info.minor}",),
    control=control,
)
