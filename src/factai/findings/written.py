"""Claims and findings as objects of texts and whole numbers: how they are kept, shown and compared."""

from collections.abc import Mapping, Sequence

from factai.corpus import text_fingerprint

from .model import (
    SOURCE,
    TURN,
    Anchor,
    Anchored,
    Cited,
    Claim,
    ClaimState,
    ControlLine,
    Detail,
    Finding,
    HintState,
    Need,
    NeedKind,
    Note,
    Pertinence,
)

_KIND_OF_ANCHOR = "text"
_READING = "R"
# In this version a finding is always supported by text that was read.
_SUPPORT = "reading"


def need_object(need: Need) -> dict[str, object]:
    described: dict[str, object] = {"kind": need.kind.value}
    if need.kind is NeedKind.SHOW:
        described.update(
            unit=need.unit, fingerprint=need.fingerprint, size=need.size, fits=need.fits
        )
    else:
        described["detail"] = None if need.detail is None else need.detail.value
        if need.count is not None:
            described["count"] = need.count
    return described


def need_of(described: Mapping[str, object]) -> Need:
    """Read a need back; what is not one raises KeyError, TypeError or ValueError."""
    kind = NeedKind(described["kind"])
    if kind is NeedKind.SHOW:
        return Need(
            kind,
            unit=_text(described["unit"]),
            fingerprint=_text_or_none(described["fingerprint"]),
            size=_whole_or_none(described["size"]),
            fits=_truth(described["fits"]),
        )
    detail = described["detail"]
    return Need(
        kind,
        None if detail is None else Detail(detail),
        _whole_or_none(described.get("count")),
    )


def anchor_object(anchor: Anchor) -> dict[str, object]:
    """Return an anchor in the form it has outside factai."""
    first, last = anchor.lines
    return {
        "kind": _KIND_OF_ANCHOR,
        "source": SOURCE,
        "state": anchor.state,
        "unit": anchor.unit,
        "interval": list(anchor.interval),
        "lines": str(first) if first == last else f"{first}-{last}",
        "quote": anchor.quote,
        "text": anchor.text,
        "reading": {
            "id": f"{_READING}{anchor.reading}",
            "fingerprint": anchor.reading_fingerprint,
        },
        "notes": [note.value for note in anchor.notes],
        "control": [{"line": one.line, "text": one.text} for one in anchor.control],
    }


def anchor_of(described: Mapping[str, object]) -> Anchor:
    """Read an anchor back; what is not one raises KeyError, TypeError or ValueError."""
    first, _, last = _text(described["lines"]).partition("-")
    start, end = _list(described["interval"])
    reading = described["reading"]
    if not isinstance(reading, Mapping):
        raise TypeError("not a reading")
    return Anchor(
        state=_text(described["state"]),
        unit=_text(described["unit"]),
        interval=(_whole(start), _whole(end)),
        lines=(int(first), int(last or first)),
        quote=_text(described["quote"]),
        text=_text(described["text"]),
        reading=int(_text(reading["id"]).removeprefix(_READING)),
        reading_fingerprint=_text(reading["fingerprint"]),
        notes=tuple(Note(note) for note in _list(described["notes"])),
        # Absent from the records of 0.1.0b1, which had none.
        control=tuple(
            _control_line(_object(one)) for one in _list(described.get("control", []))
        ),
    )


def _control_line(described: Mapping[str, object]) -> ControlLine:
    return ControlLine(_whole(described["line"]), _text(described["text"]))


def cited_object(cited: Cited) -> dict[str, object]:
    return {
        "written": cited.written,
        "hint": cited.hint.value,
        "anchor": None if cited.anchor is None else anchor_object(cited.anchor),
        "need": None if cited.need is None else need_object(cited.need),
    }


def cited_of(described: Mapping[str, object]) -> Cited:
    """Read a citation back; what is not one raises KeyError, TypeError or ValueError."""
    anchor, need = described["anchor"], described["need"]
    return Cited(
        written=_text(described["written"]),
        hint=HintState(described["hint"]),
        anchor=None if anchor is None else anchor_of(_object(anchor)),
        need=None if need is None else need_of(_object(need)),
    )


def claim_object(claim: Claim) -> dict[str, object]:
    """Return what is recorded of a claim, but for the names it takes in an archive."""
    return {
        "number": claim.number,
        "turn": TURN,
        "statement": claim.statement,
        "consequence": claim.consequence,
        "citations": [cited_object(cited) for cited in claim.citations],
        "state": claim.state.value,
        "needs": [need_object(need) for need in claim.needs],
        "pertinence": None if claim.pertinence is None else claim.pertinence.value,
        "classification": None,
        "finding": claim.finding,
    }


def described(anchored: Anchored) -> dict[str, object]:
    """Return what a reply gave, in the one form two readings of it are compared in."""
    return {
        "claims": [claim_object(claim) for claim in anchored.claims],
        "unreadable": [
            [element.number, text_fingerprint(element.text)]
            for element in anchored.unreadable
        ],
        "unreadable_reply": anchored.unreadable_reply,
    }


def finding_object(finding: Finding) -> dict[str, object]:
    """Return a finding in the form it has outside factai."""
    return {
        "id": finding.id,
        "statement": finding.statement,
        "anchors": [anchor_object(anchor) for anchor in finding.anchors],
        "evidence": [],
        "relations": [],
        "support": [_SUPPORT],
        "supports": [
            {
                "observation": support.observation,
                "claim": support.claim,
                "consequence": support.consequence,
                "lens": {
                    "name": support.lens_name,
                    "version": support.lens_version,
                    "fingerprint": support.lens_fingerprint,
                },
                "input": {"kind": support.input_kind, "question": support.question},
                # Not classified: no lens of this version has dimensions.
                "dimension": None,
                "attributes": {},
                "pertinence": (
                    None if support.pertinence is None else support.pertinence.value
                ),
            }
            for support in finding.supports
        ],
        "proposals": [],
        "first_seen": finding.first_seen,
    }


def pertinence_of(written: str | None) -> Pertinence | None:
    return None if written is None else Pertinence(written)


def state_of(written: str) -> ClaimState:
    return ClaimState(written)


def objects(value: object) -> Sequence[Mapping[str, object]]:
    """Return a list of objects read from the archive, or raise TypeError."""
    return [_object(one) for one in _list(value)]


def _object(value: object) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        raise TypeError("not an object")
    return value


def _list(value: object) -> list[object]:
    if not isinstance(value, list):
        raise TypeError("not a list")
    return value


def _text(value: object) -> str:
    if type(value) is not str:
        raise TypeError("not a text")
    return value


def _text_or_none(value: object) -> str | None:
    return None if value is None else _text(value)


def _whole(value: object) -> int:
    if type(value) is not int:
        raise TypeError("not a whole number")
    return value


def _whole_or_none(value: object) -> int | None:
    return None if value is None else _whole(value)


def _truth(value: object) -> bool:
    if type(value) is not bool:
        raise TypeError("not a truth value")
    return value
