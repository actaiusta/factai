"""What a finding stands on, one of its anchors, where a claim comes from, what an
observation did."""

from factai import knowledge
from factai.corpus import StateReader
from factai.knowledge import Kind, KnownObservation, Named, Standing
from factai.store import Archive
from factai.view.report import (
    AnchorReport,
    ObservationBlock,
    ReadingSent,
    ReplyKept,
    SentText,
    WhyReport,
)

from .covering import covering
from .naming import NamesAmbiguous, NoSuchAnchor, NoSuchName, finding_name
from .opening import Opened


class NotForWhy(Exception):
    """What was written is no name of a finding, an anchor, a claim or an observation."""


def why(opened: Opened, written: str, *, texts: bool) -> WhyReport | AnchorReport:
    """Raise NotForWhy, NoSuchName, NamesAmbiguous or NoSuchAnchor."""
    try:
        named = knowledge.named(written)
    except knowledge.NotAName:
        raise NotForWhy from None
    if named.kind is Kind.FINDING and named.number is not None:
        return _anchor(opened, named, named.number)
    archive, state = opened.archive, opened.state
    found = knowledge.resolve(archive, named)
    if isinstance(found, knowledge.Unknown):
        raise NoSuchName
    if isinstance(found, knowledge.Ambiguous):
        raise NamesAmbiguous(found.candidates, found.more)
    reader = StateReader(state, archive)
    standing = knowledge.standing_in(archive, state, reader)
    blocks = _Blocks(opened, reader, standing, texts)
    if named.kind is Kind.FINDING:
        finding = knowledge.known_finding(archive, standing, reader, found.name)
        if finding is None:
            raise NoSuchName
        newest_first = sorted(
            finding.supports,
            key=lambda one: (
                not one.validity.valid,
                -standing.observations.index(one.observation),
            ),
        )
        shown = tuple(
            blocks.of(support.observation, claim=support.claim)
            for support in newest_first
        )
        return WhyReport(finding, None, shown, standing.observations, texts)
    if named.kind is Kind.CLAIM:
        claim = knowledge.known_claim(archive, standing, found.name)
        if claim is None:
            raise NoSuchName
        shown = (blocks.of(claim.observation),)
        return WhyReport(None, claim, shown, standing.observations, texts)
    shown = (blocks.of(found.name, whole=True),)
    return WhyReport(None, None, shown, standing.observations, texts)


def _anchor(opened: Opened, named: Named, number: int) -> AnchorReport:
    """An anchor of a finding, with the text the model saw where it is anchored."""
    archive, state = opened.archive, opened.state
    name = finding_name(archive, named)
    reader = StateReader(state, archive)
    standing = knowledge.standing_in(archive, state, reader)
    finding = knowledge.known_finding(archive, standing, reader, name)
    if finding is None or not 1 <= number <= len(finding.units):
        raise NoSuchAnchor(0 if finding is None else len(finding.units))
    shown = (
        finding.anchors
        if isinstance(finding.anchors, knowledge.Withheld)
        else finding.anchors[number - 1]
    )
    return AnchorReport(name, number, finding.units[number - 1], shown)


class _Blocks:
    def __init__(
        self, opened: Opened, reader: StateReader, standing: Standing, texts: bool
    ) -> None:
        self._archive: Archive = opened.archive
        self._opened = opened
        self._reader = reader
        self._standing = standing
        self._texts = texts

    def of(
        self, name: str, *, claim: str | None = None, whole: bool = False
    ) -> ObservationBlock:
        known = knowledge.known_observation(self._archive, self._standing, name)
        if known is None:
            raise NoSuchName
        record = known.observation.record
        sizes = {step.reading: step.size or 0 for step in record.steps if step.reading}
        readings = tuple(
            ReadingSent(
                one.number,
                one.key,
                sizes.get(one.number, 0),
                self._sent(known, one.fingerprint),
            )
            for one in record.readings
        )
        reply = None
        if record.requests and record.requests[-1].response is not None:
            fingerprint = record.requests[-1].response
            # Only the size comes out here: whether the text may is decided below.
            size = len(self._archive.texts.read(fingerprint).encode("utf-8"))
            reply = ReplyKept(size, self._sent(known, fingerprint))
        claims = knowledge.claims_of(self._archive, self._standing, name)
        of_claim = next((one for one in claims if one.id == claim), None)
        if not whole:
            return ObservationBlock(known, readings, reply, claim=of_claim)
        covered = covering(
            self._archive, self._opened.state, self._reader, known.observation
        )
        unreadable = tuple(
            element
            for element in knowledge.unreadable(
                self._archive, self._standing, of_decayed=True
            )
            if element.observation == name
        )
        return ObservationBlock(
            known,
            readings,
            reply,
            claims=claims,
            unreadable=unreadable,
            coverage=covered.counts,
            starting_points_read=covered.starting_points_read,
        )

    def _sent(self, known: KnownObservation, fingerprint: str) -> SentText:
        if not self._texts:
            return SentText(fingerprint, None)
        text = knowledge.recorded_text(
            self._archive, self._standing, known.observation, fingerprint
        )
        return SentText(fingerprint, text)
