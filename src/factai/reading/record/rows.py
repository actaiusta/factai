"""The record of an observation as rows of the archive, and back."""

import json
from collections.abc import Sequence

from factai.corpus import Replacement, canonical_text
from factai.providers import ErrorKind, FinishReason
from factai.store.tables.observations import StoredCoverage, StoredReading, StoredStep

from .model import (
    CorrectionNotSent,
    CoverageOutcome,
    Covered,
    Outcome,
    Part,
    PartKind,
    Phase,
    ReadingRecord,
    Record,
    Request,
    Source,
    Step,
    Term,
)


def step_rows(record: Record) -> list[StoredStep]:
    """Return the steps of a record in their sequence: what was read, then what was asked."""
    rows = [
        StoredStep(
            sequence,
            step.phase.value,
            start=step.start,
            outcome=step.outcome.value,
            reason=step.reason,
            via=step.via,
            size=step.size,
            reading=step.reading,
        )
        for sequence, step in enumerate(record.steps, start=1)
    ]
    for number, request in enumerate(record.requests):
        rows.append(_request_row(len(rows) + 1, request))
        if number == 0 and record.not_sent is not None:
            # Decided on the first reply: it comes where the second request would.
            rows.append(
                StoredStep(
                    len(rows) + 1,
                    Phase.RESPONSE.value,
                    reason=record.not_sent.reason,
                    terms=canonical_text(
                        [
                            [term.name, term.tokens, term.source.value]
                            for term in record.not_sent.terms
                        ]
                    ),
                )
            )
    return rows


def _request_row(sequence: int, request: Request) -> StoredStep:
    finish = request.finish_reason
    return StoredStep(
        sequence,
        Phase.RESPONSE.value,
        parts=canonical_text(
            [
                [part.message, part.kind.value, part.fingerprint]
                for part in request.parts
            ]
        ),
        provider=request.provider,
        model=request.model,
        temperature=request.temperature,
        max_output_tokens=request.max_output_tokens,
        estimated_tokens=request.estimated_tokens,
        input_tokens=request.input_tokens,
        output_tokens=request.output_tokens,
        duration_ms=request.duration_ms,
        finish_reason=None if finish is None else finish.value,
        provider_finish_reason=request.provider_finish_reason,
        response=request.response,
        error=None if request.error is None else request.error.value,
    )


def reading_rows(record: Record) -> list[StoredReading]:
    return [
        StoredReading(
            number=reading.number,
            key=reading.key,
            document=reading.document,
            bytes_fingerprint=reading.bytes_fingerprint,
            document_fingerprint=reading.document_fingerprint,
            producer=reading.producer,
            rules_fingerprint=reading.rules_fingerprint,
            starts=reading.interval[0],
            ends=reading.interval[1],
            dropped=reading.dropped_after_first,
            first_line=reading.lines[0],
            last_line=reading.lines[1],
            fingerprint=reading.fingerprint,
            map=canonical_text(
                [[one.start, one.end, one.placeholder] for one in reading.replaced]
            ),
        )
        for reading in record.readings
    ]


def coverage_rows(record: Record) -> list[StoredCoverage]:
    return [
        StoredCoverage(
            covered.key,
            covered.outcome.value,
            covered.reason,
            covered.representation,
            covered.via,
            covered.placeholders,
        )
        for covered in record.coverage
    ]


def record_of(
    steps: Sequence[StoredStep],
    readings: Sequence[StoredReading],
    coverage: Sequence[StoredCoverage],
) -> Record:
    """Read a record back from its rows; a row that is not one raises ValueError or KeyError."""
    taken: list[Step] = []
    requests: list[Request] = []
    not_sent = None
    for row in steps:
        if row.terms is not None:
            not_sent = CorrectionNotSent(
                tuple(
                    Term(name, tokens, Source(source))
                    for name, tokens, source in json.loads(row.terms)
                ),
                row.reason or "",
            )
        elif row.parts is not None:
            requests.append(_request(row))
        else:
            taken.append(
                Step(
                    Phase(row.phase),
                    _text(row.start),
                    Outcome(row.outcome),
                    row.reason,
                    row.via,
                    row.size,
                    row.reading,
                )
            )
    return Record(
        steps=tuple(taken),
        readings=tuple(_reading(row) for row in readings),
        requests=tuple(requests),
        not_sent=not_sent,
        coverage=tuple(
            Covered(
                row.key,
                CoverageOutcome(row.outcome),
                row.reason,
                row.representation,
                row.via,
                row.placeholders,
            )
            for row in coverage
        ),
    )


def _request(row: StoredStep) -> Request:
    return Request(
        parts=tuple(
            Part(message, PartKind(kind), fingerprint)
            for message, kind, fingerprint in json.loads(_text(row.parts))
        ),
        provider=_text(row.provider),
        model=_text(row.model),
        temperature=row.temperature,
        max_output_tokens=_whole(row.max_output_tokens),
        estimated_tokens=_whole(row.estimated_tokens),
        input_tokens=row.input_tokens,
        output_tokens=row.output_tokens,
        duration_ms=_whole(row.duration_ms),
        finish_reason=(
            None if row.finish_reason is None else FinishReason(row.finish_reason)
        ),
        provider_finish_reason=row.provider_finish_reason,
        response=row.response,
        error=None if row.error is None else ErrorKind(row.error),
    )


def _reading(row: StoredReading) -> ReadingRecord:
    return ReadingRecord(
        number=row.number,
        key=row.key,
        document=row.document,
        bytes_fingerprint=row.bytes_fingerprint,
        document_fingerprint=row.document_fingerprint,
        producer=row.producer,
        rules_fingerprint=row.rules_fingerprint,
        interval=(row.starts, row.ends),
        dropped_after_first=row.dropped,
        lines=(row.first_line, row.last_line),
        fingerprint=row.fingerprint,
        replaced=tuple(
            Replacement(start, end, placeholder)
            for start, end, placeholder in json.loads(row.map)
        ),
    )


def _text(value: str | None) -> str:
    if value is None:
        raise ValueError("a row of the record lacks a text")
    return value


def _whole(value: int | None) -> int:
    if value is None:
        raise ValueError("a row of the record lacks a number")
    return value
