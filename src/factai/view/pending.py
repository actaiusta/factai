"""The claims waiting, grouped by what they need: the same order in the console and in JSON."""

from factai.corpus import without_source
from factai.findings import Need, NeedKind
from factai.knowledge import KnownClaim

# Needs in the order of the table of needs.
_NEED_ORDER = {kind: index for index, kind in enumerate(NeedKind)}


def need_object_written(need: Need) -> str:
    """What a need waits for: the unit to show, or the detail with its number."""
    if need.kind is NeedKind.SHOW:
        return without_source(need.unit or "")
    if need.detail is None:
        return ""
    return need.detail.value + ("" if need.count is None else f" {need.count}")


def pending_groups(
    claims: tuple[KnownClaim, ...], observations: tuple[str, ...]
) -> list[tuple[Need, tuple[KnownClaim, ...]]]:
    """Group claims by need and its object, in the order of the needs, then of the objects.

    In a group, from the newest observation, then by number; the need given with a
    group is that of its first claim. A claim with more needs is in each group.
    ``observations`` are every observation, oldest first.
    """
    newest_first = {name: -index for index, name in enumerate(observations)}
    groups: dict[tuple[int, str], list[tuple[KnownClaim, Need]]] = {}
    for claim in claims:
        for need in dict.fromkeys(claim.needs):
            key = (_NEED_ORDER[need.kind], need_object_written(need))
            groups.setdefault(key, []).append((claim, need))
    ordered = []
    for key in sorted(groups):
        members = sorted(
            groups[key],
            key=lambda one: (newest_first[one[0].observation], one[0].number),
        )
        ordered.append((members[0][1], tuple(claim for claim, _ in members)))
    return ordered


def claims_in_order(
    claims: tuple[KnownClaim, ...], observations: tuple[str, ...]
) -> tuple[KnownClaim, ...]:
    """Each claim once, where it first appears in the groups."""
    found: dict[str, KnownClaim] = {}
    for _, members in pending_groups(claims, observations):
        for claim in members:
            found.setdefault(claim.id, claim)
    return tuple(found.values())
