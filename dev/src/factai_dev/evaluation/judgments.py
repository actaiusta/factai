"""The judgments a person or an assistant gives: what is asked, how it is read."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import TypeGuard

import yaml

JUDGMENTS = "judgments.yml"
TO_JUDGE = "to-judge.md"
SUPPORT_QUESTION = (
    "Does the anchored text, with its control lines, read with the name of its unit,"
    " show every condition and every effect the claim states?"
)
_FORMAT = 1
_VERDICTS: Mapping[object, bool] = {True: True, False: False, "yes": True, "no": False}


class JudgmentsRefused(Exception):
    """The text is not a file of judgments of this version."""

    def __init__(self, field: str) -> None:
        super().__init__(field)
        self.field = field


class DrawnOtherwise(Exception):
    """The file was drawn with another seed."""

    def __init__(self, seed: int) -> None:
        super().__init__(seed)
        self.seed = seed


@dataclass(frozen=True)
class Anchored:
    unit: str
    lines: str
    text: str
    # Each line number with its text: shown with the anchor, not cited.
    control: tuple[tuple[int, str], ...] = ()


@dataclass(frozen=True)
class FoundFinding:
    """A finding to judge, with the cases that gave it and what its judge reads."""

    id: str
    finding: str
    cases: tuple[str, ...]
    sets: frozenset[str]
    statement: str
    anchors: tuple[Anchored, ...]


@dataclass(frozen=True)
class Judge:
    kind: str | None
    provider: str | None


@dataclass(frozen=True)
class Judged:
    judge: Judge
    # By item: True for yes, None when it is not judged yet.
    findings: Mapping[str, bool | None]


def complete(verdicts: Mapping[str, bool | None]) -> bool:
    """Whether there is something judged, and nothing left to judge."""
    return bool(verdicts) and None not in verdicts.values()


def numbered_findings(found: Sequence[FoundFinding]) -> tuple[FoundFinding, ...]:
    """Every finding, in the order the runs gave them, each with the name of its item."""
    return tuple(
        replace(one, id=f"support-{number:02d}")
        for number, one in enumerate(found, start=1)
    )


def to_judge_text(findings: Sequence[FoundFinding], seed: int) -> str:
    """Return the items with what their judge reads, as a person reads them."""
    lines = [
        "# To judge",
        "",
        f"Seed {seed}. Answer each item in {JUDGMENTS}: yes or no as the verdict, and",
        "the reason in one line.",
        "",
        "## Findings",
        "",
        SUPPORT_QUESTION,
    ]
    for one in findings:
        lines += [
            "",
            f"### {one.id} · {one.finding} · {', '.join(one.cases)}",
            "",
            "Claim",
            "",
            *_indented(one.statement),
        ]
        for number, anchor in enumerate(one.anchors, start=1):
            lines += [
                "",
                f"Anchor {number} · {anchor.unit} · lines {anchor.lines}",
                "",
                *_indented(anchor.text),
            ]
            if anchor.control:
                lines += [
                    "",
                    f"Control lines of anchor {number}",
                    "",
                    *(f"    {line}  {text}" for line, text in anchor.control),
                ]
    return "\n".join(lines) + "\n"


def judgments_text(findings: Sequence[FoundFinding], seed: int) -> str:
    """Return the file of judgments to fill in, each verdict empty."""
    lines = [
        f"format: {_FORMAT}",
        f"seed: {seed}",
        "# kind: author or assistant; for an assistant, its model and its provider.",
        "judge: {kind: null, model: null, provider: null}",
        f"# {SUPPORT_QUESTION}",
        "findings:" if findings else "findings: []",
    ]
    for one in findings:
        lines += [f"- id: {one.id}", f"  finding: {one.finding}", *_empty()]
    return "\n".join(lines) + "\n"


def read_judgments(text: str, seed: int, findings: Sequence[FoundFinding]) -> Judged:
    """Read the judgments of the items; raise DrawnOtherwise or JudgmentsRefused."""
    read = _read(text, seed)
    judge = read.get("judge")
    if not isinstance(judge, dict):
        raise JudgmentsRefused("judge")
    kind, provider = judge.get("kind"), judge.get("provider")
    if kind not in (None, "author", "assistant"):
        raise JudgmentsRefused("judge.kind")
    if provider is not None and not isinstance(provider, str):
        raise JudgmentsRefused("judge.provider")
    judged = Judged(
        Judge(kind, provider),
        _verdicts(
            read, "findings", [(one.id, "finding", one.finding) for one in findings]
        ),
    )
    given = any(verdict is not None for verdict in judged.findings.values())
    if given and kind is None:
        raise JudgmentsRefused("judge.kind")
    if given and kind == "assistant" and not provider:
        raise JudgmentsRefused("judge.provider")
    return judged


def _verdicts(
    read: dict[str, object], section: str, expected: list[tuple[str, str, str]]
) -> dict[str, bool | None]:
    """Read the verdicts of a section, whose items must be the expected ones, in order."""
    listed = read.get(section)
    named = [
        pair
        for item, field, value in expected
        for pair in (("id", item), (field, value))
    ]
    if not _listing(listed, named, width=2):
        raise JudgmentsRefused(section)
    verdicts = {}
    for place, ((item, _, _), one) in enumerate(zip(expected, listed, strict=True)):
        verdict = _yes_or_no(one, f"{section}[{place}]", "verdict")
        reason = one.get("reason")
        if verdict is not None and (
            not isinstance(reason, str) or not reason.strip() or "\n" in reason.strip()
        ):
            raise JudgmentsRefused(f"{section}[{place}].reason")
        verdicts[item] = verdict
    return verdicts


def _listing(
    listed: object, named: list[tuple[str, str]], width: int = 1
) -> TypeGuard[list[dict[str, object]]]:
    """Whether a list holds one mapping for each group of fields, with those values."""
    if not isinstance(listed, list) or len(listed) * width != len(named):
        return False
    return all(
        isinstance(one, dict)
        and all(
            one.get(field) == value
            for field, value in named[place * width : (place + 1) * width]
        )
        for place, one in enumerate(listed)
    )


def _read(text: str, seed: int) -> dict[str, object]:
    try:
        read = yaml.safe_load(text)
    except yaml.YAMLError:
        raise JudgmentsRefused("its form") from None
    if not isinstance(read, dict):
        raise JudgmentsRefused("its form")
    if read.get("format") != _FORMAT:
        raise JudgmentsRefused("format")
    drawn = read.get("seed")
    if not isinstance(drawn, int) or isinstance(drawn, bool):
        raise JudgmentsRefused("seed")
    if drawn != seed:
        raise DrawnOtherwise(drawn)
    return read


def _yes_or_no(one: dict[str, object], place: str, field: str) -> bool | None:
    written = one.get(field)
    if written is None:
        return None
    if not isinstance(written, bool | str) or written not in _VERDICTS:
        raise JudgmentsRefused(f"{place}.{field}")
    return _VERDICTS[written]


def _empty() -> list[str]:
    return ["  verdict: null  # yes or no", "  reason: null  # in one line"]


def _indented(text: str) -> list[str]:
    # Indented, a text of the corpus or of the model is never read as Markdown.
    return [f"    {line}" for line in text.splitlines()] or ["    "]
