"""The anchoring: each citation of a reply looked for in the text the model received."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace

from factai.corpus import (
    ShownText,
    State,
    StateReader,
    Unit,
    offset_in_text,
    text_fingerprint,
)

from .elements import Asked, Draft, Refused, drafted
from .hints import Hint, Hints
from .identity import finding_id
from .model import (
    Anchor,
    Anchored,
    Cited,
    Claim,
    ClaimState,
    ControlLine,
    Detail,
    Found,
    HintState,
    Need,
    NeedKind,
    Note,
    UnreadableElement,
)
from .reply import ReplyUnreadable, complete_elements, read_reply
from .search import candidates
from .shown import Place, Seen, Shown, ShownReading
from .text import normalised_quote
from .units import UnitsOfDocument


@dataclass(frozen=True)
class _Located:
    """An anchor with its place in the document, by which the anchors of a finding are put in order."""

    anchor: Anchor
    place: Place
    # The interval of its unit in the hidden form of the document.
    unit: tuple[int, int]


@dataclass(frozen=True)
class _Placed:
    """A citation that is anchored, with where its anchor is."""

    cited: Cited
    located: _Located


@dataclass(frozen=True)
class _Sought:
    """A citation that is not in the shown text: the corpus says what it lacks."""

    written: str
    state: HintState
    quote: str
    hinted_unit: str | None


def anchor(
    reply: str | None,
    readings: Sequence[ShownReading],
    *,
    cut: bool,
    state: State,
    reader: StateReader,
    budget_left: int,
    size_of: Callable[[Unit], int | None],
) -> Anchored:
    """Turn the reply of an observation into claims, each with what supports it or what it lacks.

    ``reply`` is None when the observation has no reply to read. ``cut`` says the
    service stopped the reply at a limit: then the claims it holds whole are read.
    ``size_of`` gives the size a unit would have as one more reading, and
    ``budget_left`` what the observation could still have sent.
    """
    if reply is None:
        return Anchored()
    try:
        elements = read_reply(reply)
    except ReplyUnreadable:
        if not cut:
            return Anchored(unreadable_reply=text_fingerprint(reply))
        elements = complete_elements(reply)
    drafts = drafted(elements)
    work = _Anchoring(Shown(readings), state, reader)
    settled = work.with_control_lines(
        [
            [work.in_shown_text(citation) for citation in draft.citations]
            for draft in drafts
            if isinstance(draft, Draft)
        ]
    )
    # One pass over the corpus for all the citations that are not in the shown text.
    sought = {
        one.quote for claim in settled for one in claim if isinstance(one, _Sought)
    }
    in_corpus = candidates(sorted(sought), state, reader)
    claims: list[Claim] = []
    findings: dict[str, Found] = {}
    claim_drafts = [draft for draft in drafts if isinstance(draft, Draft)]
    for draft, outcomes in zip(claim_drafts, settled, strict=True):
        cited = []
        located = []
        for outcome in outcomes:
            if isinstance(outcome, _Sought):
                need = _need_from_corpus(
                    outcome, in_corpus[outcome.quote], reader, budget_left, size_of
                )
                outcome = Cited(outcome.written, outcome.state, need=need)
            elif isinstance(outcome, _Placed):
                located.append(outcome.located)
                outcome = outcome.cited
            cited.append(outcome)
        claim = _claim(draft, tuple(cited))
        if claim.state is ClaimState.ANCHORED:
            ordered = sorted(
                located,
                key=lambda one: (one.place.document, one.place.start, one.place.end),
            )
            # A text cited twice the same way is one anchor.
            anchors = tuple(dict.fromkeys(one.anchor for one in ordered))
            identifier = finding_id(claim.statement, anchors)
            findings.setdefault(
                identifier, Found(identifier, claim.statement, anchors, claim.number)
            )
            claim = replace(claim, finding=identifier)
        claims.append(claim)
    return Anchored(
        claims=tuple(claims),
        unreadable=tuple(
            draft for draft in drafts if isinstance(draft, UnreadableElement)
        ),
        findings=tuple(findings.values()),
    )


class _Anchoring:
    """The search of the citations of one reply in the shown text."""

    def __init__(self, shown: Shown, state: State, reader: StateReader) -> None:
        self._shown = shown
        self._state = state
        self._reader = reader
        self._hints = Hints(shown, state, reader)
        self._units: dict[str, UnitsOfDocument] = {}
        self._texts: dict[str, ShownText] = {}

    def in_shown_text(self, citation: Asked | Refused) -> Cited | _Placed | _Sought:
        """Settle a citation by the shown text, or say that the corpus must be searched."""
        if isinstance(citation, Refused):
            return Cited(citation.written, HintState.ABSENT, need=citation.need)
        state, hint = self._hints.of(citation)
        quote = normalised_quote(citation.quote)
        if not quote:
            need = Need(NeedKind.PRECISE_QUOTE, Detail.EMPTY_QUOTE)
            return Cited(citation.written, state, need=need)
        places = self._shown.places(quote)
        hinted = [
            place
            for place, seen in places.items()
            if hint is not None and hint.holds(place, seen)
        ]
        if len(hinted) == 1:
            return self._anchored(citation, state, hinted[0], places[hinted[0]], hint)
        if len(places) == 1:
            ((place, seen),) = places.items()
            # Found, but not where the citation said: the reader of the anchor is told.
            notes = (Note.HINT_DIFFERS,) if hint is not None else ()
            return self._anchored(citation, state, place, seen, hint, notes)
        if places:
            count = len(hinted) if len(hinted) > 1 else len(places)
            need = Need(NeedKind.PRECISE_QUOTE, Detail.POSITIONS, count)
            return Cited(citation.written, state, need=need)
        # A reading named is already shown: only a unit named can choose among the corpus.
        named = hint.unit.key if hint is not None and hint.unit is not None else None
        return _Sought(citation.written, state, quote, named)

    def _anchored(
        self,
        citation: Asked,
        state: HintState,
        place: Place,
        seen: list[Seen],
        hint: Hint | None,
        notes: tuple[Note, ...] = (),
    ) -> _Placed:
        # The reading the citation named, if it shows the place; else the first.
        shown = next(
            (
                one
                for one in seen
                if hint is not None and one.reading.number == hint.reading
            ),
            seen[0],
        )
        unit = self._units_of(place.document).innermost(place.start, place.end)
        if unit is None or unit.interval is None:
            raise LookupError("a place of a reading is in a unit of its document")
        if self._shown.holds_placeholder(shown):
            notes = (Note.RESERVED_TEXT, *notes)
        found = Anchor(
            state=self._state.id,
            unit=unit.key,
            interval=self._in_unit(unit, unit.interval[0], place, shown),
            lines=shown.lines,
            quote=citation.quote,
            text=shown.text,
            reading=shown.reading.number,
            reading_fingerprint=shown.reading.fingerprint,
            notes=notes,
        )
        cited = Cited(citation.written, state, anchor=found)
        return _Placed(cited, _Located(found, place, unit.interval))

    def with_control_lines(
        self, settled: list[list[Cited | _Placed | _Sought]]
    ) -> list[list[Cited | _Placed | _Sought]]:
        """Give each anchor its control lines, asked of the corpus once per document."""
        asked: dict[str, dict[Place, tuple[int, int]]] = {}
        for outcomes in settled:
            for one in outcomes:
                if isinstance(one, _Placed):
                    place = one.located.place
                    asked.setdefault(place.document, {})[place] = one.located.unit
        numbers: dict[Place, tuple[int, ...]] = {}
        for document, places in asked.items():
            found = self._reader.control_lines(
                document, [(unit, (one.start, one.end)) for one, unit in places.items()]
            )
            numbers.update(zip(places, found, strict=True))
        return [
            [
                self._controlled(one, numbers[one.located.place])
                if isinstance(one, _Placed)
                else one
                for one in outcomes
            ]
            for outcomes in settled
        ]

    def _controlled(self, placed: _Placed, numbers: tuple[int, ...]) -> _Placed:
        """Return an anchor with its control lines, each as its reading shows it."""
        anchor = placed.located.anchor
        reading = self._shown.by_number[anchor.reading]
        lines = reading.text.split("\n")
        control = tuple(
            ControlLine(number, lines[number - reading.first_line].removesuffix("\r"))
            for number in numbers
            # Only what the model saw: the lines of the reading of the anchor.
            if 0 <= number - reading.first_line < len(lines)
        )
        if not control:
            return placed
        controlled = replace(anchor, control=control)
        return _Placed(
            replace(placed.cited, anchor=controlled),
            replace(placed.located, anchor=controlled),
        )

    def _in_unit(
        self, unit: Unit, unit_start: int, place: Place, seen: Seen
    ) -> tuple[int, int]:
        """Return where a place is in the text of a unit, which is what an anchor counts in.

        A unit that starts inside reserved text has fewer line ends than the document
        after its first placeholder: no plain shift finds a place in it.
        """
        if unit.key == seen.reading.key:
            text, dropped = seen.reading.text, seen.reading.dropped_after_first
        else:
            if unit.key not in self._texts:
                self._texts[unit.key] = self._reader.text(unit)
            shown = self._texts[unit.key]
            text, dropped = shown.text, shown.dropped_after_first
        # The first and the last character of a place are never a line end it lacks.
        first = offset_in_text(text, dropped, place.start - unit_start)
        last = offset_in_text(text, dropped, place.end - 1 - unit_start)
        return first, last + 1

    def _units_of(self, document: str) -> UnitsOfDocument:
        if document not in self._units:
            self._units[document] = UnitsOfDocument(self._reader.units(document))
        return self._units[document]


def _need_from_corpus(
    sought: _Sought,
    holders: tuple[str, ...],
    reader: StateReader,
    budget_left: int,
    size_of: Callable[[Unit], int | None],
) -> Need:
    """Say what a citation lacks from where the corpus holds its text: never an anchor.

    A text that is in the corpus and was not shown does not prove that the model
    read what surrounds it.
    """
    if not holders:
        return Need(NeedKind.SOURCE, Detail.TEXT_NOT_FOUND)
    if sought.hinted_unit in holders:
        key = sought.hinted_unit
    elif len(holders) == 1:
        key = holders[0]
    else:
        return Need(NeedKind.PRECISE_QUOTE, Detail.CANDIDATES, len(holders))
    unit = reader.unit(key or "")
    if unit is None:
        raise LookupError("a unit that holds a text is a unit of the state")
    size = size_of(unit)
    return Need(
        NeedKind.SHOW,
        unit=unit.key,
        fingerprint=unit.fingerprint,
        size=size,
        fits=size is not None and size <= budget_left,
    )


def _claim(draft: Draft, cited: tuple[Cited, ...]) -> Claim:
    needs = tuple(one.need for one in cited if one.need is not None)
    if not cited:
        needs = (Need(NeedKind.SOURCE, Detail.NO_CITATIONS),)
    return Claim(
        number=draft.number,
        statement=draft.statement,
        consequence=draft.consequence,
        citations=cited,
        # All its citations, or none: with the wrong one taken away, the claim
        # would no longer be what the model sustained.
        state=ClaimState.PENDING if needs else ClaimState.ANCHORED,
        needs=needs,
        pertinence=draft.pertinence,
    )
