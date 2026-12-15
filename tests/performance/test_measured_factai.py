"""The peak of memory written for factai is that of factai, not of the process that started it."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

MEASURED = Path(__file__).with_name("measured_factai.py")
HELD_BYTES = 300 * 1_000_000
PAGE = 4096


@pytest.mark.skipif(
    not Path("/proc/self/status").exists(),
    reason="only Linux gives the peak of a process",
)
def test_the_peak_leaves_out_the_memory_of_the_starting_process(tmp_path: Path) -> None:
    held = bytearray(HELD_BYTES)
    held[::PAGE] = b"\x01" * len(range(0, HELD_BYTES, PAGE))
    report = tmp_path / "peaks.json"

    done = subprocess.run(  # noqa: S603 - this interpreter with a script of the tests
        [sys.executable, "-I", str(MEASURED), str(report), "--version"],
        capture_output=True,
        check=False,
    )

    assert done.returncode == 0
    own_bytes = json.loads(report.read_text(encoding="utf-8"))["own"] * 1024
    assert own_bytes < HELD_BYTES / 2
