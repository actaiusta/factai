"""Writes, for each case of an evaluation run, what factai why --text says of its observation.

Usage: python -I dev/scripts/eval_check.py <folder of the work of factai-dev eval run>

One file for each case in check/ of that folder. Exits 1, with one line for each case,
when factai why ends with another code than 0.
"""

import os
import subprocess
import sys
from pathlib import Path

from factai_dev.evaluation.corpora import copy_folder
from factai_dev.evaluation.runs import RUNS, read_runs

CHECK = "check"


def main(arguments: list[str]) -> int:
    work = Path(arguments[0]).resolve()
    runs = read_runs((work / RUNS).read_text(encoding="utf-8"))
    check = work / CHECK
    check.mkdir(exist_ok=True)
    factai = Path(sys.executable).with_name("factai")
    # Absolute, or factai takes the data folder of the person and finds no archive there.
    environment = {**os.environ, "XDG_DATA_HOME": str(work / "data")}
    failed = 0
    for run in runs:
        copy = copy_folder(run.url, work)
        # The name of a case becomes the name of a file: nothing that leaves the folder.
        if copy is None or Path(run.case).name != run.case or run.case.startswith("."):
            print(
                f"eval_check: case {run.case!r} is not one to check.", file=sys.stderr
            )
            failed += 1
            continue
        done = subprocess.run(  # noqa: S603 - a list of arguments, no shell
            (str(factai), "why", run.observation, "--text", "-C", str(copy)),
            env=environment,
            capture_output=True,
            check=False,
        )
        (check / f"{run.case}.txt").write_bytes(done.stdout + done.stderr)
        if done.returncode != 0:
            print(
                f"eval_check: case {run.case}: factai why ended with code"
                f" {done.returncode}.",
                file=sys.stderr,
            )
            failed += 1
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
