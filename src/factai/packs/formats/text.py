"""Plain text: a document no format divides into units."""

from ..api import Format, Kind, Node, Span

_ROOT = "text"


def _whole(text: str) -> Node:
    return Node(_ROOT, Span(0, len(text)))


TEXT = Format(name="text", version=1, subtypes={_ROOT: Kind.TEXT}, parse=_whole)
