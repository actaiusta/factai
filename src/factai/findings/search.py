"""The search in the corpus: where a citation that was not shown is, to say what to show."""

from collections.abc import Collection

from factai.corpus import State, StateReader

from .text import Normalised
from .units import UnitsOfDocument


def candidates(
    quotes: Collection[str], state: State, reader: StateReader
) -> dict[str, tuple[str, ...]]:
    """Return, for each compared citation, the innermost units of the state that hold it.

    Every document that is read is looked at once, with its reserved text hidden.
    """
    # A citation is in a text only if its longest word is: a quick way to pass over
    # most documents without comparing them.
    words = {quote: max(quote.split(" "), key=len) for quote in quotes}
    found: dict[str, dict[str, None]] = {quote: {} for quote in quotes}
    if not quotes:
        return {}
    for document in state.documents:
        # An excluded document is not readable either.
        if not document.readable:
            continue
        hidden = reader.hidden_text(document.path)
        present = [quote for quote, word in words.items() if word in hidden]
        if not present:
            continue
        compared = Normalised(hidden)
        units = UnitsOfDocument(reader.units(document.path))
        for quote in present:
            found[quote].update(dict.fromkeys(_holders(quote, compared, units)))
    return {quote: tuple(keys) for quote, keys in found.items()}


def _holders(quote: str, compared: Normalised, units: UnitsOfDocument) -> list[str]:
    """Return the innermost unit of each occurrence of a citation in one document.

    Occurrences that lie between the same two edges of units have the same unit:
    after the first, the search goes on from the next edge, so that a citation
    repeated a million times in one unit costs one look.
    """
    holders: dict[str, None] = {}
    length = len(quote)
    at = compared.text.find(quote)
    while at >= 0:
        start, end = compared.place(at, length)
        unit = units.innermost(start, end)
        if unit is not None:
            holders[unit.key] = None
        edge = units.edge_after(start)
        further = at + 1
        if edge is not None and end <= edge:
            # The first occurrence that goes past the edge, or starts after it.
            further = max(further, compared.index_from(edge) - length + 1)
        at = compared.text.find(quote, further)
    return list(holders)
