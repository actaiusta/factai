"""The names a person writes on the command line: of a unit, or of a name of the archive."""

from collections import Counter

from factai import knowledge
from factai.corpus import Names, State, StateReader, names_of, without_source
from factai.knowledge import Named
from factai.store import Archive

# As many candidates are written; beyond them, only that there are more.
MOST_CANDIDATES = knowledge.MOST_CANDIDATES


class NoSuchUnit(Exception):
    """No key of the state ends with what was written."""


class NotADocument(Exception):
    """What was written names no unit, but files of the state that are not documents."""

    def __init__(self, reasons: tuple[tuple[str, int], ...]) -> None:
        super().__init__(reasons)
        # Each reason with how many of those files have it, in alphabetical order.
        self.reasons = reasons


class UnitsAmbiguous(Exception):
    def __init__(self, keys: tuple[str, ...], count: int) -> None:
        super().__init__(count)
        # The first keys, in their order and as the console writes them, and how
        # many there are in all.
        self.keys = keys
        self.count = count


class FolderNotUnit(Exception):
    """A folder was written where only a unit is taken."""


class NotForMap(Exception):
    """A name of the archive was written where a folder or a unit is taken."""


class NoSuchName(Exception):
    """No name of the archive starts with what was written."""


class NamesAmbiguous(Exception):
    def __init__(self, names: tuple[str, ...], more: bool) -> None:
        super().__init__(names, more)
        self.names = names
        self.more = more


class NotForShow(Exception):
    """A name of the archive was written where only a unit is taken."""


class NoSuchAnchor(Exception):
    def __init__(self, count: int) -> None:
        super().__init__(count)
        # How many anchors the finding has.
        self.count = count


def unit_key(state: State, reader: StateReader, written: str) -> str:
    """Return the key of the one unit written.

    Raise NoSuchUnit, NotADocument, UnitsAmbiguous or FolderNotUnit.
    """
    names = names_of(state, reader)
    key = state_key(state, names, written)
    if names.is_folder(key):
        raise FolderNotUnit
    return key


def named_key(names: Names, written: str) -> str:
    """Return the key of the one unit or folder written; raise NoSuchUnit or UnitsAmbiguous."""
    keys = names.named(written)
    if not keys:
        raise NoSuchUnit
    if len(keys) > 1:
        shown = tuple(names.written(key) for key in keys[:MOST_CANDIDATES])
        raise UnitsAmbiguous(shown, len(keys))
    return keys[0]


def state_key(state: State, names: Names, written: str) -> str:
    """As named_key; raise NotADocument when the files written so are not documents."""
    try:
        return named_key(names, written)
    except NoSuchUnit:
        reasons = _not_documents(state, written)
        if reasons:
            raise NotADocument(reasons) from None
        raise


def _not_documents(state: State, written: str) -> tuple[tuple[str, int], ...]:
    """The reasons of the files that are not documents whose path ends with what was written."""
    try:
        # As the paths are kept: an argument may carry bytes that are not UTF-8.
        tail = without_source(written).encode("utf-8", "surrogateescape")
    except UnicodeEncodeError:
        return ()
    if not tail or tail.endswith(b"/"):
        return ()
    counted = Counter(
        one.reason.value
        for one in state.non_documents
        if one.path == tail or one.path.endswith(b"/" + tail)
    )
    return tuple(sorted(counted.items()))


def finding_name(archive: Archive, name: Named) -> str:
    """Return the whole name of a finding; raise NoSuchName or NamesAmbiguous."""
    found = knowledge.resolve(archive, name)
    if isinstance(found, knowledge.Unknown):
        raise NoSuchName
    if isinstance(found, knowledge.Ambiguous):
        raise NamesAmbiguous(found.candidates, found.more)
    return found.name
