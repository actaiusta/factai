"""The report of the evaluation, in Markdown: each measure with its interval, threshold, outcome."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from .judgments import FoundFinding, Judged, complete
from .keys import MEASURED, Stability
from .measures import (
    Observed,
    Share,
    Spread,
    anchors_outside,
    claims_by_state,
    claims_per_thousand,
    cost,
    estimate_errors,
    ninetieth,
    pending_by_need,
    replays,
    reserved_text,
    text_not_found,
)

_STATES = ("anchored", "pending")
_KINDS = ("code", "documentation", "mixed")
_SETS = ("dev", "control")
# Below it, no anchor outside does not conclude the measure.
_CONCLUSIVE = 30
_KEYS = {"python": 0.001, "markdown": 0.005}
_SUPPORTED = 0.9
_ESTIMATE = 0.25
_ESTIMATE_ROW = "error of the token estimate, 90th percentile"


@dataclass(frozen=True)
class Reported:
    """What the report is written from."""

    observed: Sequence[Observed]
    seed: int
    version: str
    stability: Mapping[str, Stability]
    findings: Sequence[FoundFinding]
    judged: Judged


def report_text(reported: Reported) -> str:
    """Return the report of the runs, the corpora and the judgments."""
    observed = reported.observed
    complete_runs = sum(one.status == "complete" for one in observed)
    providers = ", ".join(sorted({one.provider for one in observed})) or "none"
    lines = [
        "# Evaluation report",
        "",
        f"Seed {reported.seed} · {len(observed)} observations · {complete_runs} complete"
        + f" · provider {providers} · factai {reported.version}",
        "",
        "## Thresholds",
        "",
        *_table(("Measure", "Result", "Interval", "Threshold", "Outcome")),
        *_thresholds(reported),
        *_anchoring(reported),
        *_reserved(reported.observed),
        *_judge(reported),
        *_keys(reported),
        *_replay(observed),
        *_estimate(observed),
        *_cost(observed),
    ]
    return "\n".join(lines) + "\n"


def _thresholds(reported: Reported) -> list[str]:
    rows = []
    for form, most in _KEYS.items():
        changed = sum(one.counted[form].changed for one in reported.stability.values())
        units = sum(one.counted[form].units for one in reported.stability.values())
        rows.append(
            _measured(
                f"keys changed, {form}",
                Share(changed, units),
                f"≤ {most:.1%}",
                _at_most(most),
            )
        )
    outside, _ = anchors_outside(reported.observed)
    rows.append(
        _measured(
            "anchors outside the shown text",
            outside,
            "0",
            lambda share: share.count == 0,
        )
    )
    supported = reported.judged.findings
    rows.append(_judged_row("pertinent anchors", supported, _SUPPORTED))
    for kind in _SETS:
        names = {one.id for one in reported.findings if kind in one.sets}
        if names:
            rows.append(
                _judged_row(
                    f"pertinent anchors, {kind}",
                    {name: supported[name] for name in names if name in supported},
                    _SUPPORTED,
                )
            )
    rows.append(
        _measured(
            "replays identical",
            replays(reported.observed),
            "100%",
            lambda share: share.count == share.total,
        )
    )
    errors = estimate_errors(reported.observed)["all"]
    threshold = f"≤ {_ESTIMATE:.0%}"
    if not errors:
        rows.append(_row(_ESTIMATE_ROW, "—", "—", threshold, "—"))
        return rows
    value = ninetieth(errors)
    rows.append(
        _row(
            _ESTIMATE_ROW,
            f"{value:.1%}",
            "—",
            threshold,
            "met" if value <= _ESTIMATE else "not met",
        )
    )
    return rows


def _anchoring(reported: Reported) -> list[str]:
    outside, claims = anchors_outside(reported.observed)
    states = claims_by_state(reported.observed)
    ordered = [*_STATES, *sorted(set(states) - set(_STATES))]
    needs = pending_by_need(reported.observed)
    not_found = text_not_found(reported.observed)
    unsupported = [
        one.finding
        for one in reported.findings
        if reported.judged.findings.get(one.id) is False
    ]
    lines = ["", "## Anchoring", ""]
    if outside.total < _CONCLUSIVE:
        lines.append(
            f"Anchors are {outside.total}, fewer than {_CONCLUSIVE}:"
            " the measure of the anchors outside is not conclusive."
        )
    if claims:
        lines.append(f"Anchors outside the shown text: {', '.join(claims)}")
    if unsupported:
        lines.append(f"Findings not supported: {', '.join(unsupported)}")
    lines += [
        "Claims by state: "
        + " · ".join(f"{state} {states[state]}" for state in ordered),
        "Pending claims by need: "
        + (" · ".join(f"{need} {needs[need]}" for need in sorted(needs)) or "none"),
        f"Citations source text_not_found: {not_found.count} of {not_found.total}",
    ]
    return lines


def _reserved(observed: Sequence[Observed]) -> list[str]:
    hidden = reserved_text(observed)
    placeholders = ", ".join(
        f"{label} {count}" for label, count in hidden.placeholders.items()
    )
    return [
        "",
        "## Reserved text",
        "",
        f"Readings with reserved text: {hidden.observations.count}"
        + f" of {hidden.observations.total} observations"
        + (f" · {placeholders}" if placeholders else ""),
        "Claims citing reserved text: " + (", ".join(hidden.claims) or "none"),
    ]


def _judge(reported: Reported) -> list[str]:
    judge = reported.judged.judge
    who = judge.kind or "not given yet"
    if judge.kind == "assistant":
        who += f" of {judge.provider}"
    return [
        "",
        "## Judgments",
        "",
        f"Judge: {who}",
    ]


def _keys(reported: Reported) -> list[str]:
    lines = [
        "",
        "## Keys along the commits",
        "",
        *_table(("Corpus", "Commits", *(f"{form}, changed" for form in MEASURED))),
    ]
    for url, one in reported.stability.items():
        lines.append(
            _row(
                url,
                str(one.commits),
                *(
                    f"{one.counted[form].changed} of {one.counted[form].units}"
                    for form in MEASURED
                ),
            )
        )
    return lines


def _replay(observed: Sequence[Observed]) -> list[str]:
    other = [one for one in observed if one.replay != "identical"]
    if not other:
        return []
    return [
        "",
        "## Replay from the answers",
        "",
        "Not identical: "
        + ", ".join(f"{one.case} {one.observation} {one.replay}" for one in other),
    ]


def _estimate(observed: Sequence[Observed]) -> list[str]:
    errors = estimate_errors(observed)
    if not errors["all"]:
        return []
    lines = [
        "",
        "## Token estimate",
        "",
        *_table(("Requests", "90th percentile of the error", "Requests counted")),
    ]
    for kind in ("all", *_KINDS):
        if errors.get(kind):
            name = "all requests" if kind == "all" else kind
            lines.append(
                _row(name, f"{ninetieth(errors[kind]):.1%}", str(len(errors[kind])))
            )
    return lines


def _cost(observed: Sequence[Observed]) -> list[str]:
    spent = cost(observed)
    lines = [
        "",
        "## Cost and time",
        "",
        *_table(("By observation", "Median", "90th percentile")),
    ]
    for name, measured in spent.items():
        lines.append(
            _row(name, *_spread(measured, ".1f" if "seconds" in name else ".0f"))
        )
    lines.append(
        _row(
            "claims per 1,000 tokens read",
            *_spread(claims_per_thousand(observed), ".1f"),
        )
    )
    truncated = [one for one in observed if one.cause == "truncated"]
    not_complete = [one for one in observed if one.status != "complete"]
    lines += [
        "",
        "Truncated: "
        + (
            ", ".join(
                f"{one.case} {one.observation} with {len(one.claims)} claims read"
                for one in truncated
            )
            or "none"
        ),
        f"Corrections not sent: {sum(one.corrections_not_sent for one in observed)}",
        "Not complete: "
        + (
            ", ".join(
                f"{one.case} {one.observation} {one.status} {one.cause}"
                for one in not_complete
            )
            or "none"
        ),
    ]
    return lines


def _measured(
    name: str, share: Share, threshold: str, met: Callable[[Share], bool]
) -> str:
    if share.total == 0:
        return _row(name, "0 of 0", "—", threshold, "—")
    return _row(name, *_share(share), threshold, "met" if met(share) else "not met")


def _at_most(most: float) -> Callable[[Share], bool]:
    return lambda share: share.count <= most * share.total


def _judged_row(name: str, verdicts: Mapping[str, bool | None], least: float) -> str:
    threshold = f"≥ {least:.0%}"
    if not complete(verdicts):
        given = sum(verdict is not None for verdict in verdicts.values())
        return _row(name, f"{given} of {len(verdicts)} judged", "—", threshold, "—")
    share = Share(sum(bool(verdict) for verdict in verdicts.values()), len(verdicts))
    return _measured(name, share, threshold, lambda one: one.count >= least * one.total)


def _share(share: Share) -> tuple[str, str]:
    if share.total == 0:
        return "0 of 0", "—"
    low, high = share.interval
    # A share far below 1%, as of keys among thousands of units, needs more digits.
    digits = 3 if high < 0.01 else 1
    return (
        f"{share.count} of {share.total}",
        f"{low:.{digits}%}–{high:.{digits}%}".replace("%–", "–"),
    )


def _spread(measured: Spread | None, form: str) -> tuple[str, str]:
    if measured is None:
        return "—", "—"
    return format(measured.median, form), format(measured.ninetieth, form)


def _table(heads: Sequence[str]) -> list[str]:
    return [_row(*heads), "|" + "---|" * len(heads)]


def _row(*cells: str) -> str:
    return "| " + " | ".join(cells) + " |"
