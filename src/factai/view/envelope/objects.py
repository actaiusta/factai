"""The JSON objects of findings, anchors, claims and unreadable elements.

A text held back by the protection is null, and the object that held it says so.
"""

from typing import Any

from factai.findings import TURN, Anchor, anchor_object, cited_object, need_object
from factai.knowledge import (
    KnownClaim,
    KnownFinding,
    KnownSupport,
    KnownUnreadable,
    Withheld,
)
from factai.reading import Observation
from factai.view.ordering import decay_reasons
from factai.view.text import written_lines

JsonObject = dict[str, Any]
WITHHELD = {"withheld": "protection"}
# In this version a finding is always supported by text that was read.
_SUPPORT = "reading"
_ANCHOR_FIELDS = (
    "kind",
    "source",
    "state",
    "unit",
    "interval",
    "lines",
    "quote",
    "text",
    "reading",
    "notes",
    "control",
)


def anchor_json(anchor: Anchor | Withheld, unit: str) -> JsonObject:
    """An anchor in its form; held back, the same fields, null but where it is."""
    if not isinstance(anchor, Withheld):
        return anchor_object(anchor)
    held: JsonObject = dict.fromkeys(_ANCHOR_FIELDS)
    held.update(kind="text", source="main", unit=unit)
    return held | WITHHELD


def finding_json(finding: KnownFinding) -> JsonObject:
    """A finding in the form outside factai, with whether it holds, and why not if not."""
    withheld = isinstance(finding.statement, Withheld)
    if isinstance(finding.anchors, Withheld):
        anchors = [anchor_json(finding.anchors, unit) for unit in finding.units]
    else:
        anchors = [anchor_json(anchor, anchor.unit) for anchor in finding.anchors]
    described: JsonObject = {
        "id": finding.id,
        "statement": None
        if isinstance(finding.statement, Withheld)
        else finding.statement,
        "anchors": anchors,
        "evidence": [],
        "relations": [],
        "support": [_SUPPORT],
        "supports": [_support_json(support) for support in finding.supports],
        "proposals": [],
        "first_seen": finding.first_seen,
        "valid": finding.valid,
        "places": [
            None
            if place is None
            else {"path": place.path, "lines": written_lines(place.lines)}
            for place in finding.places
        ],
    }
    if not finding.valid:
        described["reasons"] = [
            {"reason": one.reason, "unit": one.unit} for one in decay_reasons(finding)
        ]
        described["cited_in_place"] = finding.cited_in_place
    return described | (WITHHELD if withheld else {})


def claim_json(claim: KnownClaim) -> JsonObject:
    """A claim in the form of its record, with its name, its observation and whether it holds."""
    withheld = isinstance(claim.statement, Withheld)
    described: JsonObject = {
        "id": claim.id,
        "observation": claim.observation,
        "number": claim.number,
        "turn": TURN,
        "statement": None if isinstance(claim.statement, Withheld) else claim.statement,
        "consequence": None
        if isinstance(claim.consequence, Withheld)
        else claim.consequence,
        "citations": None
        if isinstance(claim.citations, Withheld)
        else [cited_object(cited) for cited in claim.citations],
        "state": claim.state.value,
        "needs": [need_object(need) for need in claim.needs],
        "pertinence": None if claim.pertinence is None else claim.pertinence.value,
        "classification": None,
        "finding": claim.finding,
        "valid": claim.validity.valid,
    }
    return described | (WITHHELD if withheld else {})


def unreadable_json(element: KnownUnreadable) -> JsonObject:
    withheld = isinstance(element.text, Withheld)
    described: JsonObject = {
        "observation": element.observation,
        "number": element.number,
        "text": None if isinstance(element.text, Withheld) else element.text,
        "valid": element.validity.valid,
    }
    return described | (WITHHELD if withheld else {})


def _support_json(support: KnownSupport) -> JsonObject:
    withheld = isinstance(support.consequence, Withheld)
    described: JsonObject = {
        "observation": support.observation,
        "claim": support.claim,
        "consequence": None
        if isinstance(support.consequence, Withheld)
        else support.consequence,
        "lens": {
            "name": support.lens_name,
            "version": support.lens_version,
            "fingerprint": support.lens_fingerprint,
        },
        "input": {"kind": support.input_kind, "question": support.question},
        # Not classified: no lens of this version has dimensions.
        "dimension": None,
        "attributes": {},
        "pertinence": None if support.pertinence is None else support.pertinence.value,
    }
    return described | (WITHHELD if withheld else {})


def status_json(observation: Observation) -> JsonObject:
    """The outcome of an observation and its cause."""
    return {
        "code": observation.status.value,
        "cause": None if observation.cause is None else observation.cause.value,
    }
