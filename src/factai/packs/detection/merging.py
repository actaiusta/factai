"""Candidates that overlap become one reserved stretch of text."""

from collections.abc import Iterable

from .candidates import Candidate, CandidateKind

_ORDER = {kind: position for position, kind in enumerate(CandidateKind)}


def merged(candidates: Iterable[Candidate]) -> tuple[Candidate, ...]:
    """Return the candidates in the order of the text, none overlapping another.

    Those that overlap become one, with the kind of the longest among them; the
    order of the kinds decides between two of the same length.
    """
    result: list[Candidate] = []
    group: list[Candidate] = []
    group_end = 0
    for candidate in sorted(candidates, key=lambda one: (one.start, one.end)):
        if group and candidate.start >= group_end:
            result.append(_as_one(group, group_end))
            group = []
        group.append(candidate)
        group_end = max(group_end, candidate.end)
    if group:
        result.append(_as_one(group, group_end))
    return tuple(result)


def _as_one(group: list[Candidate], end: int) -> Candidate:
    longest = min(group, key=lambda one: (one.start - one.end, _ORDER[one.kind]))
    return Candidate(group[0].start, end, longest.kind)
