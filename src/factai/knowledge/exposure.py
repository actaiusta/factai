"""The observations that sent the model text the current protection rules reserve."""

import json
from collections.abc import Sequence

from factai.corpus import State, StateReader, rules_fingerprint
from factai.store import Archive
from factai.store.tables import observations as tables

Stretch = tuple[int, int]


def exposes(hidden: Sequence[Stretch], reserved: Sequence[Stretch]) -> bool:
    """Say whether a stretch reserved now was not hidden, all of it, when the text was sent.

    Both are counted in the file. A stretch hidden by a wider one of earlier rules
    was not sent.
    """
    merged: list[list[int]] = []
    for start, end in sorted(hidden):
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return any(
        not any(first <= start and end <= last for first, last in merged)
        for start, end in reserved
        if end > start
    )


def exposures(archive: Archive, state: State, reader: StateReader) -> tuple[str, ...]:
    """Return the observations that sent text the current rules reserve, in their order.

    Only where the document still has the same bytes: of any other the text sent
    cannot be compared with what is reserved now.
    """
    current = rules_fingerprint()
    documents = {document.path: document for document in state.documents}
    found = []
    with archive.database.reading() as connection:
        earlier = {
            observation
            for observation, rules in tables.read_rules_used(connection)
            if rules != current
        }
        for observation in tables.read_observation_names(connection):
            if observation not in earlier:
                continue
            for reading in tables.read_readings(connection, observation):
                document = documents.get(reading.document)
                if (
                    reading.rules_fingerprint == current
                    or document is None
                    or not document.readable
                    or document.bytes_fingerprint != reading.bytes_fingerprint
                ):
                    continue
                # Read with the same key now; a key no longer found leaves the whole
                # document, as what was read cannot be placed in it.
                unit = reader.unit(reading.key) or reader.units(document.path)[0]
                hidden = [(start, end) for start, end, _ in json.loads(reading.map)]
                reserved = [(one.start, one.end) for one in reader.replaced_in(unit)]
                if exposes(hidden, reserved):
                    found.append(observation)
                    break
    return tuple(found)
