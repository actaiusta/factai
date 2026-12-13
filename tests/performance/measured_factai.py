"""Runs factai in this process, then writes its own peak of memory and its children's.

Usage: python -I measured_factai.py <report file> <arguments of factai>...
"""

import json
import resource
import sys
from pathlib import Path

from factai.interfaces.cli import main

# The processes that analyse documents are started with spawn, which imports this file
# again in each of them: without this guard each would run factai.
if __name__ == "__main__":
    report = Path(sys.argv[1])
    sys.argv = ["factai", *sys.argv[2:]]
    code = 0
    try:
        main()
    except SystemExit as stop:
        code = stop.code if isinstance(stop.code, int) else 1
    peaks = {
        "own": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "child": resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
    }
    report.write_text(json.dumps(peaks), encoding="utf-8")
    sys.exit(code)
