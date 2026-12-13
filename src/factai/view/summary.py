"""The summary of a state: its documents by format, and the files it does not read."""

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass

from factai.corpus import State


@dataclass(frozen=True)
class Counted:
    """A number, with how many each reason gives, the reasons in the order of their names."""

    total: int
    reasons: tuple[tuple[str, int], ...]


@dataclass(frozen=True)
class DocumentsSummary:
    # The documents that are not excluded: the formats share them out.
    total: int
    formats: tuple[tuple[str, int], ...]
    excluded: Counted
    # Among the total: documents whose reserved text could not be found.
    not_readable: int
    not_documents: Counted


def documents_summary(state: State) -> DocumentsSummary:
    included = [one for one in state.documents if one.exclusion is None]
    return DocumentsSummary(
        total=len(included),
        formats=_by_name(one.format for one in included),
        excluded=_counted(
            one.exclusion.value for one in state.documents if one.exclusion is not None
        ),
        not_readable=sum(not one.readable for one in included),
        not_documents=_counted(one.reason.value for one in state.non_documents),
    )


def uncommitted_files(state: State) -> int:
    """Return how many files differ from the commit: changed, added or deleted."""
    changed = [one.status for one in state.documents] + [
        one.status for one in state.non_documents
    ]
    return sum(status is not None for status in changed) + len(state.deleted)


def _counted(reasons: Iterable[str]) -> Counted:
    counted = _by_name(reasons)
    return Counted(sum(number for _, number in counted), counted)


def _by_name(names: Iterable[str]) -> tuple[tuple[str, int], ...]:
    return tuple(sorted(Counter(names).items()))
