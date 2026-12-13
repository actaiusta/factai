"""The names a person writes for an observation, a claim, a finding or one of its anchors."""

import re
from dataclasses import dataclass
from enum import Enum

from factai.store import Archive
from factai.store.tables import claims as claim_tables
from factai.store.tables import findings as finding_tables
from factai.store.tables import observations as observation_tables

# At most this many names are listed when a prefix names more than one.
MOST_CANDIDATES = 20

_WRITTEN = re.compile(
    r"(?P<kind>[OAF])-(?P<digits>[0-9a-fA-F]{4,64})"
    r"(?:\.(?P<claim>[1-9][0-9]{0,8}))?(?:#(?P<anchor>[1-9][0-9]{0,8}))?"
)


class Kind(Enum):
    OBSERVATION = "O"
    CLAIM = "A"
    FINDING = "F"


class NotAName(Exception):
    """What was written names no observation, claim, finding or anchor."""


@dataclass(frozen=True)
class Named:
    """A name as written: its kind, the start of the name, and the number after it."""

    kind: Kind
    prefix: str
    # The number of a claim, or of an anchor of a finding.
    number: int | None


@dataclass(frozen=True)
class Resolved:
    name: str
    # The anchor of a finding, counted from 1.
    anchor: int | None = None


@dataclass(frozen=True)
class Ambiguous:
    """More than one name starts so; at most so many, in their order."""

    candidates: tuple[str, ...]
    # Other names start so beyond those listed.
    more: bool = False


@dataclass(frozen=True)
class Unknown:
    """No name of the archive starts so."""


def named(written: str) -> Named:
    """Read a written name; raise NotAName.

    The digits may be written in capitals: names have them in small letters.
    """
    match = _WRITTEN.fullmatch(written)
    if match is None:
        raise NotAName
    kind = Kind(match["kind"])
    claim, anchor = match["claim"], match["anchor"]
    # A claim is named with its number, an anchor only after a finding.
    if (claim is None) == (kind is Kind.CLAIM) or (
        anchor is not None and kind is not Kind.FINDING
    ):
        raise NotAName
    number = claim or anchor
    return Named(
        kind,
        f"{kind.value}-{match['digits'].lower()}",
        None if number is None else int(number),
    )


def resolve(archive: Archive, name: Named) -> Resolved | Ambiguous | Unknown:
    with archive.database.reading() as connection:
        if name.kind is Kind.OBSERVATION:
            found = observation_tables.observation_names_from(
                connection, name.prefix, MOST_CANDIDATES + 1
            )
        elif name.kind is Kind.FINDING:
            found = finding_tables.finding_names_from(
                connection, name.prefix, MOST_CANDIDATES + 1
            )
        elif name.number is not None:
            found = claim_tables.claim_names_from(
                connection, name.prefix, name.number, MOST_CANDIDATES + 1
            )
        else:
            # Not given by named(): a claim is always named with its number.
            found = ()
    if not found:
        return Unknown()
    if len(found) > 1:
        return Ambiguous(found[:MOST_CANDIDATES], len(found) > MOST_CANDIDATES)
    return Resolved(found[0], name.number if name.kind is Kind.FINDING else None)
