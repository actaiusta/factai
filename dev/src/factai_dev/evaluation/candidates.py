"""The candidates of `secret_assignment` in the documents of a state, with their lines to judge."""

from dataclasses import dataclass

from factai.packs import CandidateKind, detect

# The lines around a candidate that its judge sees.
_AROUND = 1


@dataclass(frozen=True)
class Candidate:
    # The corpus, the path and the first line: where a person finds it.
    place: str
    lines: tuple[int, int]
    text: str


def candidates(corpus: str, path: str, text: str) -> list[Candidate]:
    """Return the stretches detection reserves as `secret_assignment`, in their order."""
    found = []
    lines = text.splitlines()
    for one in detect(text):
        if one.kind is not CandidateKind.SECRET_ASSIGNMENT:
            continue
        first = text.count("\n", 0, one.start) + 1
        last = text.count("\n", 0, max(one.start, one.end - 1)) + 1
        start, end = max(1, first - _AROUND), min(len(lines), last + _AROUND)
        found.append(
            Candidate(
                f"{corpus}:{path}:{first}",
                (start, end),
                "\n".join(lines[start - 1 : end]),
            )
        )
    return found
