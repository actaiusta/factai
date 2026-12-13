"""The units of a state and the text of each, as the archive keeps them: reserved text hidden."""

from collections.abc import Sequence

from factai.packs import CandidateKind, Controlled, ParseRefused, Span
from factai.store import Archive
from factai.store.tables import documents as document_tables

from .analysis.tasks import listed_units
from .keys import path_of, root_key, unit_key
from .model import Document, Position, Replacement, ShownText, State, Unit
from .obscuring import Reserved, offset_in_stretch, stretch_text
from .structure import FORMATS_BY_NAME

# Of a unit as it is listed: its name, where it is, what tells its text apart.
(
    _NAME,
    _SUBTYPE,
    _CONTAINER,
    _START,
    _END,
    _DROPPED_AFTER_FIRST,
    _DROPPED_AT_END,
    _FINGERPRINT,
    _FIRST_LINE,
    _LAST_LINE,
    _ALL_RESERVED,
    _FIRST_RESERVED,
    _RESERVED_COUNT,
    _CHARACTERS,
    _ENDS_WITH_LINE_END,
) = range(15)


class NothingToShow(Exception):
    """The unit has no text that may be shown: excluded, not readable, or all reserved."""

    def __init__(self, key: str) -> None:
        super().__init__(key)
        self.key = key


class _Kept:
    """What the archive keeps of a readable document."""

    def __init__(
        self,
        units: tuple[Unit, ...],
        listed: dict[str, list[object]],
        reserved: tuple[Reserved, ...],
        text: str,
    ) -> None:
        self.units = units
        self.listed = listed
        self.reserved = reserved
        # The fingerprint of the kept text of the document in its hidden form.
        self.text = text


class StateReader:
    """Gives the units of the documents of a state, and their text with the reserved one hidden.

    Nothing here opens a file of the repository: the text comes from the archive,
    where it was written already hidden.
    """

    def __init__(self, state: State, archive: Archive) -> None:
        self._documents = {document.path: document for document in state.documents}
        self._archive = archive
        self._kept: dict[str, _Kept] = {}

    def units(self, path: str) -> tuple[Unit, ...]:
        """Return the units of a document, in the order of its text; raise KeyError."""
        document = self._documents[path]
        if not document.readable:
            return (_bare_root(document),)
        return self._of(document).units

    def unit(self, key: str) -> Unit | None:
        """Return the unit with this key, or None if the state has none."""
        path = path_of(key)
        if path is None or path not in self._documents:
            return None
        return next((unit for unit in self.units(path) if unit.key == key), None)

    def reserved_in(self, unit: Unit) -> int:
        """Return how many reserved stretches fall in a unit of a readable document."""
        document = self._documents.get(unit.document)
        if document is None or not document.readable:
            return 0
        listed = self._of(document).listed.get(unit.key)
        return 0 if listed is None else _whole(listed[_RESERVED_COUNT])

    def replaced_in(self, unit: Unit) -> tuple[Replacement, ...]:
        """Return the reserved stretches that fall in a unit of a readable document.

        Also of a unit all of whose text is reserved: it has no text, but has them.
        """
        document = self._documents.get(unit.document)
        if document is None or not document.readable:
            return ()
        kept = self._of(document)
        listed = kept.listed.get(unit.key)
        if listed is None:
            return ()
        first, count = _whole(listed[_FIRST_RESERVED]), _whole(listed[_RESERVED_COUNT])
        return tuple(
            Replacement(one.start, one.end, one.placeholder)
            for one in kept.reserved[first : first + count]
        )

    def text(self, unit: Unit) -> ShownText:
        """Return the text of a unit as it may be shown; raise NothingToShow."""
        document = self._documents.get(unit.document)
        if document is None or not document.readable or not unit.has_text:
            raise NothingToShow(unit.key)
        kept = self._of(document)
        listed = kept.listed.get(unit.key)
        if listed is None:
            raise NothingToShow(unit.key)
        first, count = _whole(listed[_FIRST_RESERVED]), _whole(listed[_RESERVED_COUNT])
        return ShownText(
            text=stretch_text(
                self._archive.texts.read(kept.text),
                _whole(listed[_START]),
                _whole(listed[_END]),
                _whole(listed[_DROPPED_AFTER_FIRST]),
                _whole(listed[_DROPPED_AT_END]),
            ),
            fingerprint=str(listed[_FINGERPRINT]),
            replaced=tuple(
                Replacement(one.start, one.end, one.placeholder)
                for one in kept.reserved[first : first + count]
            ),
            dropped_after_first=_whole(listed[_DROPPED_AFTER_FIRST]),
        )

    def hidden_text(self, path: str) -> str:
        """Return the whole text of a document that is read, with its reserved text hidden.

        Raises KeyError for a path that is no document, NothingToShow for a document
        that is not read.
        """
        document = self._documents[path]
        if not document.readable:
            raise NothingToShow(root_key(path))
        return self._archive.texts.read(self._of(document).text)

    def control_lines(
        self, path: str, asked: Sequence[tuple[tuple[int, int], tuple[int, int]]]
    ) -> tuple[tuple[int, ...], ...]:
        """Return the numbers of the control lines of stretches cited in units of a document.

        Each is asked with the interval of its unit and its own, both counted in the
        hidden form of the document: its format reads that form, so no reserved text
        reaches it. A format whose text does not run, or a hidden form it cannot
        analyse, gives none.
        """
        document = self._documents[path]
        control = FORMATS_BY_NAME[document.format].control
        if control is None or not document.readable:
            return tuple(() for _ in asked)
        text = self.hidden_text(path)
        try:
            found = control(
                text, [Controlled(Span(*unit), Span(*cited)) for unit, cited in asked]
            )
        except ParseRefused:
            return tuple(() for _ in asked)
        # Counted as the lines of an anchor are: from 1, at each line feed.
        return tuple(
            tuple(text.count("\n", 0, line.start) + 1 for line in lines)
            for lines in found
        )

    def _of(self, document: Document) -> _Kept:
        kept = self._kept.get(document.path)
        if kept is None:
            kept = self._kept[document.path] = self._read(document)
        return kept

    def _read(self, document: Document) -> _Kept:
        with self._archive.database.reading() as connection:
            row = document_tables.read_obscuring(
                connection,
                document.bytes_fingerprint,
                document.path.encode("utf-8"),
                document.producer or "",
                document.rules_fingerprint or "",
            )
        if row is None or row.units is None or row.text is None:
            raise LookupError("the archive does not hold a document of the state")
        found, listed = listed_units(self._archive.texts.read(row.units))
        subtypes = FORMATS_BY_NAME[document.format].subtypes
        keys = [unit_key(document.path, _name(one[_NAME])) for one in listed]
        units = tuple(
            Unit(
                key=key,
                position=Position.ROOT if one[_NAME] is None else Position.INNER,
                kind=subtypes[str(one[_SUBTYPE])],
                subtype=str(one[_SUBTYPE]),
                container=None
                if one[_CONTAINER] is None
                else keys[_whole(one[_CONTAINER])],
                document=document.path,
                interval=(_whole(one[_START]), _whole(one[_END])),
                lines=(_whole(one[_FIRST_LINE]), _whole(one[_LAST_LINE])),
                fingerprint=str(one[_FINGERPRINT]),
                producer=document.producer,
                has_text=not one[_ALL_RESERVED],
                characters=None if one[_ALL_RESERVED] else _whole(one[_CHARACTERS]),
                ends_with_line_end=not one[_ALL_RESERVED]
                and _flag(one[_ENDS_WITH_LINE_END]),
            )
            for key, one in zip(keys, listed, strict=True)
        )
        reserved = tuple(
            Reserved(start, end, CandidateKind(kind), number)
            for number, (start, end, kind) in enumerate(found, start=1)
        )
        return _Kept(units, dict(zip(keys, listed, strict=True)), reserved, row.text)


def _bare_root(document: Document) -> Unit:
    """Return the one unit of a document with no text to show: it declares the coverage."""
    subtype = next(iter(FORMATS_BY_NAME[document.format].subtypes))
    return Unit(
        key=root_key(document.path),
        position=Position.ROOT,
        kind=FORMATS_BY_NAME[document.format].subtypes[subtype],
        subtype=subtype,
        container=None,
        document=document.path,
        interval=None,
        lines=None,
        fingerprint=None,
        producer=document.producer,
        has_text=False,
        characters=None,
        ends_with_line_end=False,
    )


def _name(listed: object) -> str | None:
    return None if listed is None else str(listed)


def _whole(listed: object) -> int:
    if type(listed) is not int:
        raise TypeError("not a position")
    return listed


def _flag(listed: object) -> bool:
    if type(listed) is not bool:
        raise TypeError("not a flag")
    return listed


def offset_in_document(shown: ShownText, offset: int) -> int:
    """Return how far from the start of its unit, in the document, a character of a text is."""
    return offset_in_stretch(shown.text, shown.dropped_after_first, offset)
