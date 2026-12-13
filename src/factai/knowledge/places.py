"""Where the anchors of a finding are in the state it is looked at in."""

from collections.abc import Mapping, Sequence

from factai import findings
from factai.corpus import StateReader
from factai.findings import Anchor, Support
from factai.store import Archive
from factai.store.tables import observations as tables
from factai.store.tables.observations import StoredReading

from .model import Place
from .standing import Standing


def moved(lines: tuple[int, int], read_from: int, now_from: int) -> tuple[int, int]:
    """Return the lines of an anchor once the reading it lies in starts at another line.

    The reading holds, so its text is the same: the anchor is as far from its start.
    """
    shift = now_from - read_from
    return lines[0] + shift, lines[1] + shift


def holding_support(supports: Sequence[Support], standing: Standing) -> Support | None:
    """Return the latest support whose observation holds, or None.

    Of two claims of the same observation, the one that comes first in the reply.
    """
    order = {name: index for index, name in enumerate(standing.observations)}
    holding = [one for one in supports if standing.holds(one.observation)]
    return min(
        holding,
        key=lambda one: (-order[one.observation], _number(one.claim)),
        default=None,
    )


def _number(claim: str) -> int:
    """Return the place of a claim in its reply: the end of its name."""
    return int(claim.rpartition(".")[2])


def matching(anchor: Anchor, among: Sequence[Anchor]) -> Anchor | None:
    """Return the anchor of another claim of the same finding that cites the same text."""
    cited = findings.cited_as(anchor)
    return next((one for one in among if findings.cited_as(one) == cited), None)


class Placing:
    """Works out where anchors are in a state, keeping what it reads of the archive."""

    def __init__(
        self, archive: Archive, standing: Standing, reader: StateReader
    ) -> None:
        self._archive = archive
        self._standing = standing
        self._reader = reader
        self._readings: dict[str, Mapping[int, StoredReading]] = {}
        self._anchors: dict[str, tuple[Anchor, ...]] = {}

    def places(self, finding: findings.Finding) -> tuple[Place | None, ...]:
        """Return where each anchor is, through a reading of a support that holds.

        A finding none of whose supports holds has no place in the state.
        """
        support = holding_support(finding.supports, self._standing)
        if support is None:
            return (None,) * len(finding.anchors)
        theirs = (
            finding.anchors
            if support.claim == finding.claim
            else self._anchors_of(support)
        )
        readings = self._readings_of(support.observation)
        return tuple(
            self._place(matching(anchor, theirs), readings)
            for anchor in finding.anchors
        )

    def _place(
        self, anchor: Anchor | None, readings: Mapping[int, StoredReading]
    ) -> Place | None:
        reading = None if anchor is None else readings.get(anchor.reading)
        if anchor is None or reading is None:
            return None
        unit = self._reader.unit(reading.key)
        if unit is None or unit.lines is None:
            return None
        return Place(
            unit.document, moved(anchor.lines, reading.first_line, unit.lines[0])
        )

    def _readings_of(self, observation: str) -> Mapping[int, StoredReading]:
        if observation not in self._readings:
            with self._archive.database.reading() as connection:
                read = tables.read_readings(connection, observation)
            self._readings[observation] = {one.number: one for one in read}
        return self._readings[observation]

    def _anchors_of(self, support: Support) -> tuple[Anchor, ...]:
        """Return the anchors of the claim of a support; raise findings.ClaimsUnreadable."""
        if support.claim not in self._anchors:
            with self._archive.database.reading() as connection:
                recorded = findings.recorded(
                    connection, self._archive.texts, support.observation
                )
            for claim in recorded.claims:
                self._anchors[findings.claim_id(support.observation, claim.number)] = (
                    tuple(
                        cited.anchor
                        for cited in claim.citations
                        if cited.anchor is not None
                    )
                )
        return self._anchors.get(support.claim, ())
