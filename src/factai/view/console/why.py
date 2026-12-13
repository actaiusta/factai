"""`factai why` in the console: a finding, a claim or an observation, and what stands behind."""

from collections.abc import Mapping

from factai.corpus import path_of, without_source
from factai.findings import ClaimState
from factai.knowledge import KnownClaim, Withheld
from factai.reading import Status
from factai.view.names import claim_name, shortest_names
from factai.view.pending import need_object_written
from factai.view.report import ObservationBlock, SentText, WhyReport
from factai.view.text import shortened, started

from .ask import asked_lines, coverage_line, step_rows
from .finding_block import WITHHELD, anchor_lines, continued, finding_blocks
from .findings import need_header
from .lines import LABEL_WIDTH, Line, Piece, Style, indented, joined, labelled
from .observation_lines import cause_written, observation_line

# The texts of a reply and of a reading start here: never at the first column.
_TEXT = "    "
# A consequence goes on two spaces further than its marker.
_CONSEQUENCE_ON = _TEXT + "  "
# Between the end of the longest key of the readings and their size.
_GAP = 3
# A reading's number takes this room after a label.
_NUMBER_WIDTH = 4


def why_lines(report: WhyReport) -> tuple[Line, ...]:
    names = dict(
        shortest_names(
            [
                *report.observations,
                *((report.finding.id,) if report.finding else ()),
                *(
                    claim.finding
                    for block in report.blocks
                    for claim in (block.claims or ())
                    if claim.finding is not None
                ),
                *(
                    (report.claim.finding,)
                    if report.claim and report.claim.finding
                    else ()
                ),
            ]
        )
    )
    lines: list[Line] = []
    if report.finding is not None:
        finding = report.finding
        lines.extend(
            finding_blocks(
                [finding], names, decayed=not finding.valid, with_consequences=False
            )
        )
        if finding.valid:
            lines.append(_supports(report, names))
    elif report.claim is not None:
        lines.extend(_claim(report.claim, names))
    for block in report.blocks:
        if lines:
            lines.append(())
        lines.extend(_block(block, names, texts=report.texts))
    return tuple(lines)


def _supports(report: WhyReport, names: Mapping[str, str]) -> Line:
    parts: list[Line] = [(Piece(str(len(report.blocks))),)]
    parts.extend(
        (
            Piece(names[block.known.observation.id], Style.NAME),
            Piece(" "),
            Piece(_standing(block), Style.KEYWORD),
        )
        for block in report.blocks
    )
    return labelled("Supports", *joined(parts))


def _standing(block: ObservationBlock) -> str:
    return "observation valid" if block.known.validity.valid else "observation decayed"


def _claim(claim: KnownClaim, names: Mapping[str, str]) -> list[Line]:
    header = [
        Piece(claim_name(claim.number, claim.observation, names), Style.NAME),
        Piece(" · "),
        Piece(claim.state.value, Style.KEYWORD),
    ]
    if claim.pertinence is not None:
        header.extend((Piece(" · "), Piece(claim.pertinence.value, Style.KEYWORD)))
    lines: list[Line] = [tuple(header)]
    if isinstance(claim.statement, Withheld):
        lines.append((Piece(_TEXT + WITHHELD, Style.QUIET),))
    else:
        # The whole claim: here it is what is asked about.
        lines.extend(continued(claim.statement, _TEXT))
    lines.extend(_consequence(claim.consequence, _TEXT, decayed=False))
    lines.extend(_citations(claim))
    for index, need in enumerate(claim.needs):
        label = labelled("Needs") if index == 0 else indented()
        lines.append((*label, *need_header(need)))
    if claim.finding is not None:
        lines.append(labelled("Finding", Piece(names[claim.finding], Style.NAME)))
    return lines


def _citations(claim: KnownClaim) -> list[Line]:
    if isinstance(claim.citations, Withheld):
        return [labelled("Citations", Piece(WITHHELD, Style.QUIET))]
    lines: list[Line] = []
    for number, cited in enumerate(claim.citations, start=1):
        if cited.anchor is not None:
            place = path_of(cited.anchor.unit) or cited.anchor.unit
            outcome = f"anchored {place}:{anchor_lines(cited.anchor)}"
        elif cited.need is not None:
            outcome = (
                f"{cited.need.kind.value} {need_object_written(cited.need)}".strip()
            )
        else:
            outcome = ""
        pieces = (
            Piece(f"{number}  "),
            Piece(shortened(cited.written)),
            Piece(f" · hint {cited.hint.value}"),
            Piece(f" · {outcome}" if outcome else "", Style.KEYWORD),
        )
        label = labelled("Citations") if number == 1 else indented()
        lines.append((*label, *pieces))
    return lines


def _consequence(
    consequence: str | Withheld, indent: str, *, decayed: bool
) -> list[Line]:
    if not consequence:
        return []
    said = " · observation decayed" if decayed else ""
    marker = Piece(f"{indent}→ (model, not verified{said}) ", Style.QUIET)
    if isinstance(consequence, Withheld):
        return [(marker, Piece(WITHHELD, Style.QUIET))]
    first, *rest = shortened(consequence).split("\n")
    return [
        (marker, Piece(first)),
        *((Piece(indent + "  " + line),) for line in rest),
    ]


def _block(
    block: ObservationBlock, names: Mapping[str, str], *, texts: bool
) -> list[Line]:
    observation = block.known.observation
    identity = observation.identity
    lines: list[Line] = [
        observation_line(block.known, names),
        labelled("State", Piece(identity.state[:12])),
        labelled(
            "Lens",
            Piece(
                f"{identity.lens.name} {identity.lens.version}"
                f" · {identity.model.provider}:{identity.model.name}"
            ),
        ),
        *asked_lines(identity.asked.question, identity.asked.starting_points),
    ]
    if block.claim is not None:
        claim = block.claim
        said = [Piece(claim_name(claim.number, claim.observation, names), Style.NAME)]
        if claim.pertinence is not None:
            said.extend((Piece(" · "), Piece(claim.pertinence.value, Style.KEYWORD)))
        lines.append(labelled("Claim", *said))
        lines.extend(
            _consequence(
                claim.consequence,
                " " * LABEL_WIDTH,
                decayed=not block.known.validity.valid,
            )
        )
    if block.claims is not None:
        rows = step_rows(
            observation.record.steps, prefix="", number_width=_NUMBER_WIDTH
        )
        lines.extend(
            (*(labelled("Steps") if index == 0 else indented()), *row)
            for index, row in enumerate(rows)
        )
    lines.extend(_readings(block, texts=texts))
    lines.extend(_reply(block, texts=texts))
    if block.claims is not None and block.coverage is not None:
        lines.append(
            coverage_line(
                block.coverage,
                block.starting_points_read,
                len(identity.asked.starting_points),
            )
        )
        lines.extend(_claims(block.claims, names))
        if block.unreadable:
            lines.append(labelled("Unreadable", Piece(str(len(block.unreadable)))))
        if observation.status is not Status.COMPLETE:
            outcome = observation.status.value
            if observation.cause is not None:
                outcome += f" ({cause_written(observation)})"
            lines.append(labelled("Status", Piece(outcome, Style.WARNING)))
    return lines


def _readings(block: ObservationBlock, *, texts: bool) -> list[Line]:
    keys = [without_source(one.key) for one in block.readings]
    width = max((len(key) for key in keys), default=0) + _GAP
    lines: list[Line] = []
    for index, (reading, key) in enumerate(zip(block.readings, keys, strict=True)):
        label = labelled("Readings") if index == 0 else indented()
        lines.append(
            (
                *label,
                Piece(f"R{reading.number}".ljust(_NUMBER_WIDTH), Style.NAME),
                Piece(key.ljust(width), Style.PLACE),
                Piece(f"{reading.tokens:,} tokens   "),
                Piece(f"fp {reading.sent.fingerprint[:12]}", Style.QUIET),
            )
        )
        if texts:
            lines.append(
                (Piece(f"R{reading.number} {key} · text kept, redacted", Style.QUIET),)
            )
            lines.extend(_text(reading.sent))
    return lines


def _reply(block: ObservationBlock, *, texts: bool) -> list[Line]:
    if block.reply is None:
        return [labelled("Reply", Piece("none"))]
    lines: list[Line] = [labelled("Reply", Piece(f"{block.reply.size:,} bytes kept"))]
    if texts:
        lines.append((Piece("reply · text kept", Style.QUIET),))
        lines.extend(_text(block.reply.kept))
    return lines


def _text(sent: SentText) -> list[Line]:
    if isinstance(sent.text, Withheld):
        return [(Piece(_TEXT + WITHHELD, Style.QUIET),)]
    text = sent.text or ""
    # An empty line has no indent: spaces at the end of a line say nothing.
    return [
        (Piece(_TEXT + line if line else ""),)
        for line in text.removesuffix("\n").split("\n")
    ]


def _claims(claims: tuple[KnownClaim, ...], names: Mapping[str, str]) -> list[Line]:
    lines: list[Line] = []
    for index, claim in enumerate(claims):
        state = claim.state.value
        if claim.state is ClaimState.ANCHORED and claim.finding is not None:
            what = [Piece(f" {state} · "), Piece(names[claim.finding], Style.NAME)]
        else:
            kinds = ", ".join(dict.fromkeys(need.kind.value for need in claim.needs))
            what = [Piece(f" {state}"), Piece(f" · {kinds}" if kinds else "")]
        statement = claim.statement
        shown = (
            WITHHELD if isinstance(statement, Withheld) else f'"{started(statement)}"'
        )
        label = labelled("Claims") if index == 0 else indented()
        lines.append(
            (
                *label,
                Piece(claim_name(claim.number, claim.observation, names), Style.NAME),
                *what,
                Piece(f"  {shown}"),
            )
        )
    return lines
