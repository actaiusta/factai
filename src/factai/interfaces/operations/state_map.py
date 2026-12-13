"""The folders, documents and units of the state, as a tree."""

from collections.abc import Iterator

from factai import knowledge
from factai.corpus import (
    ROOT_FOLDER,
    Folder,
    State,
    StateReader,
    Unit,
    folder_holding,
    folders_of,
    names_of,
    without_source,
)
from factai.packs import Kind
from factai.view.report import MapReport, MapRow

from .naming import NotForMap, state_key
from .opening import Opened
from .unit_text import unit_size

_FOLDER_KIND = "namespace"
_FOLDER_SUBTYPE = "folder"


def state_map(
    opened: Opened, written: str | None, depth: int, every_value: bool
) -> MapReport:
    """Raise NotForMap, NoSuchUnit, NotADocument or UnitsAmbiguous."""
    if written is not None:
        try:
            knowledge.named(written)
        except knowledge.NotAName:
            pass
        else:
            # What the archive records is opened with why: map reads the state.
            raise NotForMap
    reader = StateReader(opened.state, opened.archive)
    names = names_of(opened.state, reader)
    top = ROOT_FOLDER if written is None else state_key(opened.state, names, written)
    tree = _Tree(opened.state, reader, every_value)
    forms = names.shortest_forms()
    rows = tuple(
        tree.row(key, forms[key], level) for level, key in tree.below(top, depth)
    )
    return MapReport(tree.row(top, forms[top], 0), depth, rows)


class _Tree:
    """Every folder and unit of the state, with what each holds."""

    def __init__(self, state: State, reader: StateReader, every_value: bool) -> None:
        self._state = state
        self._reader = reader
        self._every_value = every_value
        self._folders: dict[str, Folder] = {one.key: one for one in folders_of(state)}
        self._units: dict[str, Unit] = {}
        self._holder: dict[str, str | None] = {
            key: one.container for key, one in self._folders.items()
        }
        self._inside: dict[str, list[str]] = {key: [] for key in self._folders}
        for folder in self._folders.values():
            if folder.container is not None:
                self._inside[folder.container].append(folder.key)
        for document in state.documents:
            for unit in reader.units(document.path):
                holder = unit.container or folder_holding(document.path)
                self._units[unit.key] = unit
                self._holder[unit.key] = holder
                self._inside.setdefault(holder, []).append(unit.key)
        for key in self._folders:
            # A folder lists its folders and documents in the order of their paths;
            # a unit keeps the order of the text.
            self._inside[key].sort(key=without_source)

    def below(self, top: str, depth: int) -> Iterator[tuple[int, str]]:
        """Each row under the top, with its level, down to the depth, in the order shown."""

        def down(key: str, level: int) -> Iterator[tuple[int, str]]:
            for child in self._shown(key):
                yield level, child
                if level < depth:
                    yield from down(child, level + 1)

        return down(top, 1)

    def row(self, key: str, written: str, level: int) -> MapRow:
        holder = self._holder[key]
        if key in self._folders:
            inside = self._inside[key]
            folders = sum(1 for one in inside if one in self._folders)
            return MapRow(
                key,
                written,
                level,
                holder,
                True,
                _FOLDER_KIND,
                _FOLDER_SUBTYPE,
                None,
                None,
                None,
                None,
                None,
                None,
                len(inside) - folders,
                folders,
            )
        unit = self._units[key]
        text = unit_size(self._state, unit)
        values = sum(1 for one in self._inside.get(key, ()) if self._is_value(one))
        shown = len(self._inside.get(key, ())) - values
        return MapRow(
            key,
            written,
            level,
            holder,
            False,
            unit.kind.value,
            unit.subtype,
            unit.lines,
            text.tokens,
            text.outcome,
            text.reason,
            shown,
            values,
            None,
            None,
        )

    def _shown(self, key: str) -> list[str]:
        inside = self._inside.get(key, [])
        if self._every_value:
            return inside
        return [one for one in inside if not self._is_value(one)]

    def _is_value(self, key: str) -> bool:
        unit = self._units.get(key)
        return unit is not None and unit.kind is Kind.VALUE
