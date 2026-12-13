"""How each observation of the archive stands in a state, and whether its texts may come out."""

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from types import MappingProxyType

from factai.corpus import State, StateReader, rules_fingerprint
from factai.reading import Validity, validity_in
from factai.store import Archive
from factai.store.tables import observations as tables


@dataclass(frozen=True)
class Standing:
    """Every observation of the archive, as it stands in one state.

    Worked out after the last observation was written: a later one is not in it.
    """

    state: str
    # In the order the observations were made.
    observations: tuple[str, ...]
    validity: Mapping[str, Validity]
    shown: frozenset[str]

    def holds(self, observation: str) -> bool:
        return self.validity[observation].valid

    def may_show(self, observation: str) -> bool:
        return observation in self.shown


def may_show(validity: Validity, rules_used: Collection[str], current: str) -> bool:
    """Say whether the kept texts of an observation may come out.

    They may if it holds, as it was then sent the text the current rules give, or if
    every text it read was hidden by the current rules. One that read nothing sent
    nothing of the corpus.
    """
    return validity.valid or all(rules == current for rules in rules_used)


def standing_in(archive: Archive, state: State, reader: StateReader) -> Standing:
    with archive.database.reading() as connection:
        observations = tables.read_observation_names(connection)
        used = tables.read_rules_used(connection)
    validity = validity_in(archive, state, reader, observations)
    rules: dict[str, set[str]] = {}
    for observation, fingerprint in used:
        rules.setdefault(observation, set()).add(fingerprint)
    current = rules_fingerprint()
    return Standing(
        state=state.id,
        observations=observations,
        validity=MappingProxyType(dict(validity)),
        shown=frozenset(
            observation
            for observation in observations
            if may_show(validity[observation], rules.get(observation, ()), current)
        ),
    )
