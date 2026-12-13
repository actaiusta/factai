"""The fields of `factai why`: the finding, the anchor or the claim named, and their
observations."""

from factai.knowledge import Withheld
from factai.view.report import AnchorReport, ObservationBlock, SentText, WhyReport

from .ask import observation_json, steps_json
from .objects import (
    WITHHELD,
    JsonObject,
    anchor_json,
    claim_json,
    finding_json,
    unreadable_json,
)


def why_fields(report: WhyReport) -> JsonObject:
    """The fields of the envelope this command fills, in the order of the console."""
    return {
        "findings": () if report.finding is None else (finding_json(report.finding),),
        "pending": () if report.claim is None else (claim_json(report.claim),),
        "data": {"observations": [_block_json(block) for block in report.blocks]},
    }


def anchor_data(report: AnchorReport) -> JsonObject:
    return {
        "anchor": {
            "finding": report.finding,
            "number": report.number,
            **anchor_json(report.anchor, report.unit),
        }
    }


def _block_json(block: ObservationBlock) -> JsonObject:
    shown = block.known.shown
    described = observation_json(block.known.observation) | {
        "valid": block.known.validity.valid,
        "readings": [
            {
                "number": reading.number,
                "key": reading.key,
                "tokens": reading.tokens,
                "fingerprint": reading.sent.fingerprint,
            }
            | _text_json(reading.sent, shown)
            for reading in block.readings
        ],
        "reply": None
        if block.reply is None
        else {"fingerprint": block.reply.kept.fingerprint, "bytes": block.reply.size}
        | _text_json(block.reply.kept, shown),
    }
    if block.claim is not None:
        described["claim"] = claim_json(block.claim)
    if block.claims is not None:
        described["steps"] = steps_json(block.known.observation.record.steps)
        described["coverage"] = {
            outcome.value: count for outcome, count in (block.coverage or {}).items()
        }
        described["claims"] = [claim_json(claim) for claim in block.claims]
        described["unreadable"] = [unreadable_json(one) for one in block.unreadable]
    return described


def _text_json(sent: SentText, shown: bool) -> JsonObject:
    """The text, when asked for and allowed out; held back, it says so even unasked."""
    if not shown or isinstance(sent.text, Withheld):
        return {"text": None} | WITHHELD
    return {"text": sent.text}
