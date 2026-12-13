"""The units of a Python document: definitions and assignments, wherever they are written."""

import ast
from collections.abc import Iterator, Sequence
from enum import Enum

from ...api import Name, Node, Piece, Span
from .source import Source
from .statements import (
    Definition,
    assigned_name,
    is_overload,
    is_part_of_a_property,
    subtype_of_assignment,
)

ROOT = "module"

Label = tuple[Piece, ...]


class _Container(Enum):
    """What the nearest unit around a statement is: it decides what a definition is."""

    MODULE = "module"
    CLASS = "class"
    FUNCTION = "function"


def tree(module: ast.Module, text: str) -> Node:
    """Return the root of the units of a parsed document."""
    units = _Units(Source(text))
    children = tuple(units.of(module.body, _Container.MODULE, ()))
    return Node(ROOT, Span(0, len(text)), children=children)


class _Units:
    def __init__(self, source: Source) -> None:
        self._source = source

    def of(
        self, body: Sequence[ast.stmt], container: _Container, label: Label
    ) -> Iterator[Node]:
        """Yield the units written in a body, also inside its `if`, `try` and loops.

        ``label`` is the innermost condition around the body inside its container.
        """
        position = 0
        while position < len(body):
            statement = body[position]
            if isinstance(statement, Definition):
                together = _one_unit(body, position, container)
                yield self._definition(together, container, label)
                position += len(together)
                continue
            if isinstance(statement, ast.ClassDef):
                yield self._class(statement, label)
            elif container is not _Container.FUNCTION and assigned_name(statement):
                yield self._assignment(statement, label)
            else:
                yield from self._inside(statement, container, label)
            position += 1

    def _definition(
        self, together: Sequence[Definition], container: _Container, label: Label
    ) -> Node:
        first = together[0]
        if container is _Container.MODULE:
            subtype = "function"
        elif container is _Container.FUNCTION:
            subtype = "inner_function"
        else:
            subtype = "property" if is_part_of_a_property(first) else "method"
        return Node(
            subtype,
            Span(
                self._source.start_of_definition(first), self._source.end(together[-1])
            ),
            Name((self._source.name_of_definition(first),), label),
            tuple(
                unit
                for definition in together
                for unit in self.of(definition.body, _Container.FUNCTION, ())
            ),
        )

    def _class(self, statement: ast.ClassDef, label: Label) -> Node:
        return Node(
            "class",
            Span(
                self._source.start_of_definition(statement), self._source.end(statement)
            ),
            Name((self._source.name_of_definition(statement),), label),
            tuple(self.of(statement.body, _Container.CLASS, ())),
        )

    def _assignment(self, statement: ast.stmt, label: Label) -> Node:
        name = assigned_name(statement)
        assert name is not None  # noqa: S101 - the caller found it
        return Node(
            subtype_of_assignment(statement, name.id),
            self._source.span(statement),
            Name((self._source.span(name),), label),
        )

    def _inside(
        self, statement: ast.stmt, container: _Container, label: Label
    ) -> Iterator[Node]:
        """Yield the units inside a compound statement: they belong to its container."""
        if isinstance(statement, ast.If):
            yield from self._alternatives(statement, "if", container)
        elif isinstance(statement, ast.Try | ast.TryStar):
            yield from self.of(statement.body, container, ("try",))
            for handler in statement.handlers:
                yield from self.of(handler.body, container, self._caught(handler))
            yield from self.of(statement.orelse, container, ("try-else",))
            yield from self.of(statement.finalbody, container, ("finally",))
        elif isinstance(statement, ast.For | ast.AsyncFor | ast.While):
            yield from self.of(statement.body, container, label)
            yield from self.of(statement.orelse, container, label)
        elif isinstance(statement, ast.With | ast.AsyncWith):
            yield from self.of(statement.body, container, label)
        elif isinstance(statement, ast.Match):
            for case in statement.cases:
                yield from self.of(case.body, container, label)

    def _alternatives(
        self, statement: ast.If, keyword: str, container: _Container
    ) -> Iterator[Node]:
        condition = self._source.span(statement.test)
        yield from self.of(statement.body, container, (f"{keyword} ", condition))
        following = statement.orelse
        if len(following) == 1 and self._source.starts_with("elif", following[0]):
            assert isinstance(following[0], ast.If)  # noqa: S101 - only an `if` is written so
            yield from self._alternatives(following[0], "elif", container)
        else:
            yield from self.of(following, container, ("else",))

    def _caught(self, handler: ast.ExceptHandler) -> Label:
        if handler.type is None:
            return ("except",)
        return ("except ", self._source.span(handler.type))


def _one_unit(
    body: Sequence[ast.stmt], position: int, container: _Container
) -> list[Definition]:
    """Return a definition with those right after it that make one unit with it.

    The signatures of one function, declared one by one before it, and the parts of
    one property are a single thing for the rest of the code.
    """
    first = body[position]
    assert isinstance(first, Definition)  # noqa: S101 - the caller found it
    together = [first]
    signatures = is_overload(first)
    parts = container is _Container.CLASS and is_part_of_a_property(first)
    for following in body[position + 1 :]:
        if not isinstance(following, Definition) or following.name != first.name:
            break
        if signatures:
            together.append(following)
            if not is_overload(following):
                break
        elif parts and is_part_of_a_property(following):
            together.append(following)
        else:
            break
    return together
