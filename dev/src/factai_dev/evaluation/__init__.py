"""`factai-dev eval`: the cases of the evaluation, run with a model, and their report."""

from .command import run_cases
from .report_command import report_runs

__all__ = ["report_runs", "run_cases"]
