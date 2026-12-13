"""The `data` of `factai map`: the container and its rows, with whole keys."""

from factai.view.report import MapReport, MapRow

from .objects import JsonObject


def map_data(report: MapReport) -> JsonObject:
    return {
        "container": _row(report.container),
        "depth": report.depth,
        "rows": [_row(row) for row in report.rows],
    }


def _row(row: MapRow) -> JsonObject:
    lines = None
    if row.lines is not None:
        first, last = row.lines
        lines = str(first) if first == last else f"{first}-{last}"
    return {
        "key": row.key,
        "container": row.container,
        "level": row.level,
        "kind": row.kind,
        "subtype": row.subtype,
        "lines": lines,
        "tokens": row.tokens,
        "outcome": row.outcome,
        "reason": row.reason,
        "inside": row.inside,
        "values": row.values,
        "documents": row.documents,
        "folders": row.folders,
    }
