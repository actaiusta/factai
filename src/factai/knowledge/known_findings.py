"""The findings of the archive in a state, with the consequences that may be shown."""

from factai import findings
from factai.corpus import StateReader
from factai.findings.text import normalised_quote
from factai.store import Archive
from factai.store.tables import findings as tables

from .citations import cited_in_place
from .model import Consequence, KnownFinding, KnownSupport, Withheld
from .places import Placing
from .standing import Standing


def known_findings(
    archive: Archive, standing: Standing, reader: StateReader
) -> tuple[KnownFinding, ...]:
    """Return every finding of the archive, valid or not, in the order of their names.

    Raises findings.ClaimsUnreadable.
    """
    with archive.database.reading() as connection:
        found = [
            findings.finding(connection, name)
            for name in tables.read_finding_names(connection)
        ]
    placing = Placing(archive, standing, reader)
    return tuple(
        _known(one, standing, placing, reader) for one in found if one is not None
    )


def known_finding(
    archive: Archive, standing: Standing, reader: StateReader, name: str
) -> KnownFinding | None:
    """Return a finding by its whole name, or None; raise findings.ClaimsUnreadable."""
    with archive.database.reading() as connection:
        found = findings.finding(connection, name)
    if found is None:
        return None
    return _known(found, standing, Placing(archive, standing, reader), reader)


def consequences(finding: KnownFinding) -> tuple[Consequence, ...]:
    """Return what follows from a finding according to the observations that hold.

    Each consequence once, compared with its spaces reduced, from the oldest
    observation. One drawn from text that has changed no longer describes the state,
    even while another support keeps the finding valid.
    """
    seen: set[str] = set()
    found = []
    for support in finding.supports:
        text = support.consequence
        if not support.validity.valid or isinstance(text, Withheld):
            continue
        compared = normalised_quote(text)
        if compared and compared not in seen:
            seen.add(compared)
            found.append(Consequence(support.observation, text))
    return tuple(found)


def _known(
    finding: findings.Finding,
    standing: Standing,
    placing: Placing,
    reader: StateReader,
) -> KnownFinding:
    producer = findings.observation_of(finding.claim)
    shown = standing.may_show(producer)
    valid = any(standing.validity[one.observation].valid for one in finding.supports)
    return KnownFinding(
        id=finding.id,
        statement=finding.statement if shown else Withheld(producer),
        anchors=finding.anchors if shown else Withheld(producer),
        units=tuple(anchor.unit for anchor in finding.anchors),
        supports=tuple(
            KnownSupport(
                observation=support.observation,
                claim=support.claim,
                consequence=(
                    support.consequence
                    if standing.may_show(support.observation)
                    else Withheld(support.observation)
                ),
                lens_name=support.lens_name,
                lens_version=support.lens_version,
                lens_fingerprint=support.lens_fingerprint,
                input_kind=support.input_kind,
                question=support.question,
                pertinence=support.pertinence,
                validity=standing.validity[support.observation],
            )
            for support in finding.supports
        ),
        claim=finding.claim,
        first_seen=finding.first_seen,
        # Withheld anchors show no lines: neither do their places.
        places=placing.places(finding) if shown else (None,) * len(finding.anchors),
        # Worked out from the anchors as kept, even when they may not be shown:
        # only the answer leaves.
        cited_in_place=None if valid else cited_in_place(finding.anchors, reader),
    )
