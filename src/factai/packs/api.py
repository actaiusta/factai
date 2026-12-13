"""The contract of a format: what it declares, and what it says of a document.

A format returns stretches of the document, not text: names and shown text are
built elsewhere, where the reserved text is known, so a format cannot let a secret
out, not even by mistake. The one text a format makes, of a title without its
markup, it makes from a title whose reserved text is already hidden.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from enum import Enum
from typing import Protocol


class Kind(Enum):
    """What a unit is, whatever the format that found it."""

    NAMESPACE = "namespace"
    TYPE = "type"
    CALLABLE = "callable"
    VALUE = "value"
    SECTION = "section"
    TEXT = "text"
    # Not produced yet: listed so that whoever lists the kinds already knows them.
    RESOURCE = "resource"
    CHANGE = "change"


class Naming(Enum):
    """How the units of a format take their names."""

    # What each is called in its container, after the name of the container: `Session.send`.
    MEMBERS = "members"
    # The anchor of its title, unique in its document: `usage`.
    SECTIONS = "sections"


class Interval(Protocol):
    """A stretch of a text, from ``start`` to ``end`` excluded, counted in characters."""

    @property
    def start(self) -> int: ...

    @property
    def end(self) -> int: ...


@dataclass(frozen=True)
class Span:
    """A stretch of the text of a document."""

    start: int
    end: int


@dataclass(frozen=True)
class Controlled:
    """A stretch cited in a unit, whose control lines are asked for."""

    unit: Span
    cited: Span


# A piece of a name: a stretch of the document, or words the format always writes.
Piece = Span | str


@dataclass(frozen=True)
class Name:
    """Where the name of a unit is written in its document."""

    written: tuple[Piece, ...]
    # What tells the unit from another of the same name in the same container.
    label: tuple[Piece, ...] = ()


@dataclass(frozen=True)
class Node:
    """A unit of a document as its format finds it: where it is, not what it is called."""

    subtype: str
    span: Span
    # None for the root, which is named by its document.
    name: Name | None = None
    children: tuple["Node", ...] = ()


class ParseRefused(Exception):
    """The text is not written in the format; it says nothing of the text."""


@dataclass(frozen=True)
class Format:
    """A format: which documents are written in it, and how one is divided into units."""

    name: str
    # Grows whenever the same text may give another tree.
    version: int
    # The kind of every subtype the format gives to a node.
    subtypes: Mapping[str, Kind]
    # Return the root of the tree of a text, or raise ParseRefused.
    parse: Callable[[str], Node]
    # Endings of a file name, in lower case and with their dot.
    extensions: frozenset[str] = frozenset()
    # Words of a first line that starts with `#!`.
    interpreters: frozenset[str] = frozenset()
    # What else decides the tree of a text: the interpreter, a library.
    depends_on: tuple[str, ...] = ()
    naming: Naming = Naming.MEMBERS
    # Return the text of a title without its markup. It is given the title with its
    # reserved text already written as an ellipsis, so it cannot bring any into a name.
    title_text: Callable[[str], str] = str
    # Return, for each cited stretch, its control lines: the lines of its unit that
    # decide by their syntax whether it runs, each as a stretch. Raise ParseRefused.
    # None for a format whose text does not run.
    control: (
        Callable[[str, Sequence[Controlled]], tuple[tuple[Span, ...], ...]] | None
    ) = None

    @property
    def producer(self) -> str:
        """What a stored tree was made by: the same text and producer give the same tree."""
        return " ".join((f"{self.name}/{self.version}", *self.depends_on))
