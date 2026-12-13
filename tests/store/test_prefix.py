"""Tests of the names found by prefix: no character of what a person wrote is a pattern."""

import contextlib
import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest

from factai.store.tables import claims, findings, observations
from factai.store.tables.prefix import bounds


@pytest.fixture
def names() -> Iterator[sqlite3.Connection]:
    connection = sqlite3.connect(":memory:")
    for table in ("observations", "findings"):
        connection.execute(f"CREATE TABLE {table} (id TEXT PRIMARY KEY)")
    connection.execute("CREATE TABLE claims (id TEXT PRIMARY KEY, number INTEGER)")
    for name in ("O-3c1a00", "O-3c1a01", "O-3c2b00", "O-3c1é"):
        connection.execute("INSERT INTO observations VALUES (?)", (name,))
    for name in ("F-abfe00", "F-abff00"):
        connection.execute("INSERT INTO findings VALUES (?)", (name,))
    for name, number in (("A-3c1a00.1", 1), ("A-3c1a00.10", 10), ("A-3c1a01.1", 1)):
        connection.execute("INSERT INTO claims VALUES (?, ?)", (name, number))
    yield connection
    connection.close()


@pytest.mark.parametrize(
    ("prefix", "found"),
    [
        ("O-3c1a", ("O-3c1a00", "O-3c1a01")),
        ("O-3c1a01", ("O-3c1a01",)),
        ("O-3c", ("O-3c1a00", "O-3c1a01", "O-3c1é", "O-3c2b00")),
        # What LIKE would read as any text, or any character.
        ("O-%", ()),
        ("O-3c1_", ()),
        ("O-3c1a00%", ()),
        ("O-3C1A", ()),
    ],
)
def test_observations_found_are_those_whose_names_start_with_the_prefix(
    names: sqlite3.Connection, prefix: str, found: tuple[str, ...]
) -> None:
    assert observations.observation_names_from(names, prefix, 20) == found


def test_at_most_so_many_are_found_and_claims_by_their_number(
    names: sqlite3.Connection,
) -> None:
    assert observations.observation_names_from(names, "O-", 2) == (
        "O-3c1a00",
        "O-3c1a01",
    )
    assert findings.finding_names_from(names, "F-abf", 20) == ("F-abfe00", "F-abff00")
    assert findings.finding_names_from(names, "F-abf_", 20) == ()
    assert claims.claim_names_from(names, "A-3c1a", 1, 20) == (
        "A-3c1a00.1",
        "A-3c1a01.1",
    )
    assert claims.claim_names_from(names, "A-3c1a00", 10, 20) == ("A-3c1a00.10",)
    assert claims.claim_names_from(names, "A-%", 1, 20) == ()
    assert bounds("O-ab") == ("O-ab", "O-ab\U0010ffff")


def test_finding_that_names_a_claim_the_archive_lacks_is_refused_when_written(
    tmp_path: Path,
) -> None:
    """The claim is written after its finding: the name is checked when both are."""
    from factai.store.tables import create

    finding = findings.StoredFinding("F-abfe00", "s", "[]", "A-3c1a00.1", "state")
    with contextlib.closing(
        sqlite3.connect(tmp_path / "archive.sqlite3", isolation_level=None)
    ) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("BEGIN")
        create(connection)
        connection.execute("COMMIT")

        connection.execute("BEGIN")
        findings.write_findings(connection, [finding])
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute("COMMIT")
