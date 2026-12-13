"""The report of a replay: each observation compared, with its counts, and the totals.

Worked out once, from the replays, for both the lines and the JSON document.
"""

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import Enum

from factai import knowledge

from .differences import Change, changes

# An element that is not a claim, by the key its recorded form has.
_NOT_CLAIMS = ("unreadable", "unreadable_reply")


class Outcome(Enum):
    IDENTICAL = "identical"
    DIFFERS = "differs"
    # The state is now recorded as read otherwise: the observation is not replayed.
    READ_OTHERWISE = "read_otherwise"


@dataclass(frozen=True)
class Tally:
    """Claims by state, needs by kind and detail, and the findings of a reply."""

    states: Mapping[str, int]
    needs: Mapping[str, int]
    findings: frozenset[str]


@dataclass(frozen=True)
class Counts:
    """The same counts, as recorded and as the replay gives them."""

    recorded: Mapping[str, int]
    replayed: Mapping[str, int]


@dataclass(frozen=True)
class Findings:
    lost: tuple[str, ...]
    gained: tuple[str, ...]
    unchanged: int


@dataclass(frozen=True)
class Compared:
    """An observation replayed, and what changed in its reply."""

    name: str
    elements: int
    differing: tuple[int, ...]
    changes: tuple[Change, ...]
    # Whether the texts of the changes may come out (see knowledge.Replayed).
    texts_shown: bool
    claims: Counts
    needs: Counts
    # How many places went from one state to another.
    transitions: Mapping[tuple[str, str], int]
    findings: Findings

    @property
    def outcome(self) -> Outcome:
        return Outcome.DIFFERS if self.differing else Outcome.IDENTICAL


@dataclass(frozen=True)
class NotReplayed:
    """An observation whose state is now recorded as read otherwise."""

    name: str
    # Fingerprints of the structure of the state: when observed, and now.
    recorded: str
    now: str

    @property
    def outcome(self) -> Outcome:
        return Outcome.READ_OTHERWISE


@dataclass(frozen=True)
class Totals:
    observations: int
    # Every outcome, also when none had it, in the order of Outcome.
    outcomes: Mapping[Outcome, int]
    claims: Counts
    needs: Counts
    transitions: Mapping[tuple[str, str], int]
    lost: int
    gained: int
    unchanged: int


@dataclass(frozen=True)
class ReplayReport:
    observations: tuple[Compared | NotReplayed, ...]
    # Every observation of the archive: a name is shortened among all of them.
    names: tuple[str, ...]
    totals: Totals

    @property
    def compared(self) -> tuple[Compared, ...]:
        return tuple(one for one in self.observations if isinstance(one, Compared))

    @property
    def identical(self) -> bool:
        """Whether every observation was replayed and gave its reply as recorded."""
        return all(one.outcome is Outcome.IDENTICAL for one in self.observations)


def replay_report(
    replayed: Iterable[tuple[str, knowledge.Replayed | knowledge.ReadDifferently]],
    names: Sequence[str],
) -> ReplayReport:
    """Compare each observation replayed, by its whole name, and add up the totals."""
    observations = tuple(
        _compared(name, one)
        if isinstance(one, knowledge.Replayed)
        else NotReplayed(name, one.recorded, one.now)
        for name, one in replayed
    )
    return ReplayReport(observations, tuple(names), _totals(observations))


def tally(elements: Mapping[int, object]) -> Tally:
    states: Counter[str] = Counter()
    needs: Counter[str] = Counter()
    findings = set()
    for element in elements.values():
        if not isinstance(element, Mapping):
            continue
        states[_state(element)] += 1
        for need in element.get("needs") or ():
            needs[_need(need)] += 1
        finding = element.get("finding")
        if isinstance(finding, str):
            findings.add(finding)
    return Tally(dict(states), dict(needs), frozenset(findings))


def transitions(
    recorded: Mapping[int, object], replayed: Mapping[int, object]
) -> Mapping[tuple[str, str], int]:
    """How many places went from one state to another; "none" where there was nothing."""
    moved: Counter[tuple[str, str]] = Counter()
    for number in sorted(recorded.keys() | replayed.keys()):
        before = _state_at(recorded, number)
        after = _state_at(replayed, number)
        if before != after:
            moved[before, after] += 1
    return dict(moved)


def _compared(name: str, replayed: knowledge.Replayed) -> Compared:
    before = tally(replayed.recorded)
    after = tally(replayed.replayed)
    return Compared(
        name=name,
        elements=len(replayed.recorded.keys() | replayed.replayed.keys()),
        differing=replayed.differing,
        changes=changes(replayed.recorded, replayed.replayed),
        texts_shown=replayed.texts_shown,
        claims=Counts(before.states, after.states),
        needs=Counts(before.needs, after.needs),
        transitions=transitions(replayed.recorded, replayed.replayed),
        findings=Findings(
            lost=tuple(sorted(before.findings - after.findings)),
            gained=tuple(sorted(after.findings - before.findings)),
            unchanged=len(before.findings & after.findings),
        ),
    )


def _totals(observations: Iterable[Compared | NotReplayed]) -> Totals:
    outcomes = dict.fromkeys(Outcome, 0)
    claims_before: Counter[str] = Counter()
    claims_after: Counter[str] = Counter()
    needs_before: Counter[str] = Counter()
    needs_after: Counter[str] = Counter()
    moved: Counter[tuple[str, str]] = Counter()
    lost = gained = unchanged = count = 0
    for one in observations:
        count += 1
        outcomes[one.outcome] += 1
        if not isinstance(one, Compared):
            continue
        claims_before.update(one.claims.recorded)
        claims_after.update(one.claims.replayed)
        needs_before.update(one.needs.recorded)
        needs_after.update(one.needs.replayed)
        moved.update(one.transitions)
        lost += len(one.findings.lost)
        gained += len(one.findings.gained)
        unchanged += one.findings.unchanged
    return Totals(
        observations=count,
        outcomes=outcomes,
        claims=Counts(dict(claims_before), dict(claims_after)),
        needs=Counts(dict(needs_before), dict(needs_after)),
        transitions=dict(moved),
        lost=lost,
        gained=gained,
        unchanged=unchanged,
    )


def _state(element: Mapping[str, object]) -> str:
    for kind in _NOT_CLAIMS:
        if kind in element:
            return kind
    return str(element.get("state"))


def _state_at(elements: Mapping[int, object], number: int) -> str:
    element = elements.get(number)
    return _state(element) if isinstance(element, Mapping) else "none"


def _need(need: object) -> str:
    if not isinstance(need, Mapping):
        return "unknown"
    detail = need.get("detail")
    kind = str(need.get("kind"))
    return kind if detail is None else f"{kind} {detail}"
