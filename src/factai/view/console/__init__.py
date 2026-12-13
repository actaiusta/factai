"""The console: lines of pieces, each with the role that gives its colour."""

from .anchor import anchor_lines_of
from .ask import ask_lines, plan_lines
from .findings import findings_lines
from .left_behind import left_behind_lines
from .lines import Line, Piece, Style, plain
from .removal import (
    NO_ARCHIVE,
    NONE_GONE,
    NOTHING_REMOVED,
    OBSERVATION_QUESTION,
    archive_lines,
    archive_question,
    gone_lines,
    observation_lines,
    removed_count_line,
    removed_folder_line,
    removed_observation_line,
)
from .show import unit_lines
from .state_map import map_lines
from .status import first_run_line, status_lines
from .why import why_lines

__all__ = [
    "NONE_GONE",
    "NOTHING_REMOVED",
    "NO_ARCHIVE",
    "OBSERVATION_QUESTION",
    "Line",
    "Piece",
    "Style",
    "anchor_lines_of",
    "archive_lines",
    "archive_question",
    "ask_lines",
    "findings_lines",
    "first_run_line",
    "gone_lines",
    "left_behind_lines",
    "map_lines",
    "observation_lines",
    "plain",
    "plan_lines",
    "removed_count_line",
    "removed_folder_line",
    "removed_observation_line",
    "status_lines",
    "unit_lines",
    "why_lines",
]
