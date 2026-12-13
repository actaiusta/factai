"""`factai status` in the console."""

from pathlib import Path

from factai.corpus import State
from factai.view.names import shortest_names, without_home
from factai.view.ordering import in_order
from factai.view.report import StatusReport
from factai.view.summary import Counted, documents_summary, uncommitted_files

from .finding_block import decay_pieces
from .lines import Line, Piece, Style, indented, joined, labelled

# Decayed findings listed without --findings.
FIRST_DECAYED = 5
# The fingerprints and the revision are shown by their start, as git shows a commit.
_SHOWN_DIGITS = 12


def status_lines(
    report: StatusReport, *, home: Path, every_decayed: bool
) -> tuple[Line, ...]:
    lines = [
        _state(report),
        labelled("Archive", Piece(without_home(report.archive, home), Style.PLACE)),
        _documents(report),
        *_knowledge(report, every_decayed),
    ]
    if report.exposed:
        count = len(report.exposed)
        lines.append(
            labelled(
                "Exposure",
                Piece(f"{count} {_plural(count, 'observation')}", Style.WARNING),
                Piece(" sent text that the current protection rules reserve"),
            )
        )
    return tuple(lines)


def first_run_line(state: State, archive: Path, home: Path) -> Line:
    """The line that says a repository was indexed for the first time, and where."""
    total = documents_summary(state).total
    return (
        Piece(f"First run in this repository: {total} {_plural(total, 'document')}"),
        Piece(" indexed; the archive is in "),
        Piece(without_home(archive, home), Style.PLACE),
        Piece("."),
    )


def _state(report: StatusReport) -> Line:
    state = report.state
    line = labelled("State", Piece(state.revision[:_SHOWN_DIGITS], Style.NAME))
    if state.uncommitted is None:
        return line
    files = uncommitted_files(state)
    return (
        *line,
        Piece(f" + uncommitted ({files} {_plural(files, 'file')}, fingerprint "),
        Piece(state.uncommitted[:_SHOWN_DIGITS], Style.QUIET),
        Piece(")"),
    )


def _documents(report: StatusReport) -> Line:
    summary = documents_summary(report.state)
    parts = [
        (Piece(str(summary.total)),),
        *((Piece(f"{name} {count}"),) for name, count in summary.formats),
        _counted("excluded", summary.excluded),
        (Piece(f"not readable {summary.not_readable}"),),
        _counted("not documents", summary.not_documents),
    ]
    return labelled("Documents", *joined(parts))


def _counted(label: str, counted: Counted) -> Line:
    if not counted.reasons:
        return (Piece(f"{label} {counted.total}"),)
    reasons = ", ".join(f"{reason} {count}" for reason, count in counted.reasons)
    return (Piece(f"{label} {counted.total} ({reasons})"),)


def _knowledge(report: StatusReport, every_decayed: bool) -> list[Line]:
    valid = sum(finding.valid for finding in report.findings)
    decayed = in_order(tuple(one for one in report.findings if not one.valid))
    lines = [
        labelled(
            "Knowledge",
            Piece(f"valid {valid} · decayed {len(decayed)} · pending {report.pending}"),
        )
    ]
    names = shortest_names(finding.id for finding in report.findings)
    shown = decayed if every_decayed else decayed[:FIRST_DECAYED]
    for finding in shown:
        lines.append(
            indented(
                Piece(names[finding.id], Style.NAME),
                Piece("  "),
                *decay_pieces(finding),
            )
        )
    if len(decayed) > len(shown):
        more = len(decayed) - len(shown)
        lines.append(
            indented(Piece(f"… {more} more: factai status --findings", Style.QUIET))
        )
    return lines


def _plural(count: int, word: str) -> str:
    return word if count == 1 else f"{word}s"
