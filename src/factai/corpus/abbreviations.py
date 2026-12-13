"""The units and folders a person names by the end of their key."""

from collections import Counter
from dataclasses import dataclass

from .folders import ROOT_FOLDER, folders_of
from .keys import abbreviates, tails, without_source
from .model import State
from .reading import StateReader

# Written after a folder, so that it reads as one; written by a person, it names folders only.
_FOLDER_MARK = "/"


@dataclass(frozen=True)
class Names:
    """Every key of a state a person may write: of its units, then of its folders."""

    units: tuple[str, ...]
    folders: tuple[str, ...]

    def is_folder(self, key: str) -> bool:
        return key in self.folders

    def named(self, written: str) -> tuple[str, ...]:
        """Return the keys a written text names, in key order.

        A whole key, with or without its source, names that key alone: the console
        writes keys without the source, and what it writes must name what it wrote.
        Every key is compared: the text is never read as a pattern.
        """
        keys: tuple[str, ...] = (*self.units, *self.folders)
        if written.endswith(_FOLDER_MARK) and len(written) > len(_FOLDER_MARK):
            written, keys = written[: -len(_FOLDER_MARK)], self.folders
        whole = tuple(key for key in keys if written in (key, without_source(key)))
        if whole:
            return whole
        return tuple(sorted(key for key in keys if abbreviates(written, key)))

    def written(self, key: str) -> str:
        """Return a key as the console writes it: without its source, a folder with its mark."""
        if key == ROOT_FOLDER or not self.is_folder(key):
            return without_source(key)
        return without_source(key) + _FOLDER_MARK

    def shortest_forms(self) -> dict[str, str]:
        """Return, for every key, the shortest text that names it alone, as the console writes it.

        A tail from a boundary that no other key has, or the key without its source.
        """
        keys = (*self.units, *self.folders)
        folders = set(self.folders)
        ends = {key: tails(key) for key in keys}
        counted = Counter(tail for key in keys for tail in ends[key])
        forms = {}
        for key in keys:
            alone = [tail for tail in ends[key] if counted[tail] == 1]
            form = min([*alone, without_source(key)], key=lambda one: (len(one), one))
            if key == ROOT_FOLDER or key not in folders:
                forms[key] = form
            else:
                forms[key] = form + _FOLDER_MARK
        return forms


def names_of(state: State, reader: StateReader) -> Names:
    """Return every key of the state a person may write."""
    units = tuple(
        unit.key for document in state.documents for unit in reader.units(document.path)
    )
    return Names(units, tuple(folder.key for folder in folders_of(state)))
