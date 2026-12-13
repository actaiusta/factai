"""The tables of the archive: one module for each group of tables that belong together."""

import sqlite3

from . import (
    claims,
    documents,
    findings,
    meta,
    observations,
    states,
    validity,
)

# In creation order: a table comes after the tables it refers to, but for a finding,
# which names the claim it was first written from.
GROUPS = (meta, documents, states, observations, validity, findings, claims)


def create(connection: sqlite3.Connection) -> None:
    """Create every table of the schema; to be run inside one transaction."""
    for group in GROUPS:
        for statement in group.CREATE:
            connection.execute(statement)
