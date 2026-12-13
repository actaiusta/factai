"""How long factai takes, and how much memory it holds, on the repositories of reference.

The targets hold on the machine of reference, the standard Linux runner that GitHub gives
to public repositories, with 4 processors and 16 GB, and the oldest supported Python.
"""

import json
import os
import shutil
import subprocess
import sys
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest
from factai_dev.evaluation.corpora import copy_at

pytestmark = pytest.mark.performance

CORPORA_VARIABLE = "PERFORMANCE_CORPORA"
MEASURED = Path(__file__).with_name("measured_factai.py")
# A value over its target by more than a fifth fails.
MARGIN = 1.2
# A delay of the machine lengthens one run: the best of three is the time of factai.
TRIES = 3
PROCESSORS = 4
# A machine of 16 GB gives a little less to its processes.
MEMORY_BYTES = 15 * 2**30
MB = 1_000_000
QUESTION = "What does it do?"
# ask --plan sends nothing: the model is never called, and no port answers at this address.
MODEL = {
    "FACTAI_MODEL_PROVIDER": "local",
    "FACTAI_MODEL_NAME": "reference",
    "FACTAI_MODEL_CONTEXT_TOKENS": "32000",
    "FACTAI_MODEL_BASE_URL": "http://127.0.0.1:9",
    "FACTAI_MODEL_TIMEOUT_S": "600",
}


@dataclass(frozen=True)
class Reference:
    name: str
    url: str
    revision: str
    changed: str
    start: str
    first_index_seconds: float
    status_seconds: float
    plan_seconds: float
    memory_mb: int


REFERENCES = (
    Reference(
        name="requests",
        url="https://github.com/psf/requests",
        revision="611c6162cbc4ac2020a2f91c7cfa4f3abf9bbb60",
        changed="src/requests/sessions.py",
        start="main:src/requests/sessions.py::Session.request",
        first_index_seconds=3,
        status_seconds=0.5,
        plan_seconds=0.5,
        memory_mb=300,
    ),
    Reference(
        name="django",
        url="https://github.com/django/django",
        revision="31c3e4cf7544597600141d9be60bd919371114c9",
        changed="django/db/models/query.py",
        start="main:django/db/models/query.py::QuerySet.bulk_create",
        first_index_seconds=60,
        status_seconds=2,
        plan_seconds=2,
        memory_mb=1500,
    ),
)


@dataclass(frozen=True)
class Run:
    seconds: float
    peak_bytes: int


@dataclass(frozen=True)
class Indexed:
    """A copy of a repository of reference with its archive after the first index."""

    copy: Path
    home: Path
    first_runs: tuple[Run, ...]


def processors() -> int:
    if hasattr(os, "sched_getaffinity"):
        return len(os.sched_getaffinity(0))
    return os.cpu_count() or 1


def memory_bytes() -> int:
    return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")


def peak_bytes(maxrss: int) -> int:
    # The system gives the peak in bytes on macOS, in KiB on Linux.
    return maxrss if sys.platform == "darwin" else maxrss * 1024


def run(copy: Path, home: Path, *arguments: str) -> Run:
    """Run factai as a command in the copy, with its archive under home."""
    report = home / "peaks.json"
    environment = {
        "PATH": os.environ["PATH"],
        "HOME": str(home),
        "XDG_DATA_HOME": str(home / "data"),
        "XDG_CONFIG_HOME": str(home / "config"),
        **MODEL,
    }
    started = time.perf_counter()
    done = subprocess.run(  # noqa: S603 - this interpreter with a script of the tests
        [sys.executable, "-I", str(MEASURED), str(report), *arguments],
        cwd=copy,
        env=environment,
        capture_output=True,
        check=False,
    )
    seconds = time.perf_counter() - started
    assert done.returncode == 0
    peaks = json.loads(report.read_text(encoding="utf-8"))
    # Each process that analyses documents has its own peak, and the peaks may coincide:
    # the largest of them, once for each processor, bounds what they hold together.
    held = peak_bytes(peaks["own"]) + peak_bytes(peaks["child"]) * processors()
    return Run(seconds=seconds, peak_bytes=held)


def limit(target: float) -> float:
    return target * MARGIN


@pytest.fixture(scope="session")
def corpora() -> Path:
    if processors() < PROCESSORS or memory_bytes() < MEMORY_BYTES:
        pytest.skip(
            f"the targets hold on {PROCESSORS} processors and 16 GB: this machine "
            f"has {processors()} processors and {memory_bytes() // 2**30} GiB"
        )
    folder = os.environ.get(CORPORA_VARIABLE, "")
    if not folder:
        pytest.skip(f"{CORPORA_VARIABLE} names no folder for the copies of the corpora")
    return Path(folder)


@pytest.fixture(scope="session")
def indexed(
    corpora: Path, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[dict[str, Indexed]]:
    done = {}
    for reference in REFERENCES:
        copy = copy_at(reference.url, reference.revision, corpora, os.environ)
        home = tmp_path_factory.mktemp(reference.name)
        runs = []
        for _ in range(TRIES):
            shutil.rmtree(home / "data", ignore_errors=True)
            runs.append(run(copy, home, "status"))
        done[reference.name] = Indexed(copy=copy, home=home, first_runs=tuple(runs))
    yield done


@pytest.mark.parametrize("reference", REFERENCES, ids=lambda one: one.name)
def test_first_index_with_protection(
    reference: Reference, indexed: dict[str, Indexed]
) -> None:
    best = min(one.seconds for one in indexed[reference.name].first_runs)

    assert best <= limit(reference.first_index_seconds)


@pytest.mark.parametrize("reference", REFERENCES, ids=lambda one: one.name)
def test_memory_of_the_first_index(
    reference: Reference, indexed: dict[str, Indexed]
) -> None:
    least = min(one.peak_bytes for one in indexed[reference.name].first_runs)

    assert least <= limit(reference.memory_mb) * MB


@pytest.mark.parametrize("reference", REFERENCES, ids=lambda one: one.name)
def test_status_after_one_file_changes(
    reference: Reference, indexed: dict[str, Indexed]
) -> None:
    here = indexed[reference.name]
    changed = here.copy / reference.changed
    original = changed.read_bytes()
    runs = []
    try:
        for count in range(TRIES):
            changed.write_bytes(original + f"\n# changed {count}\n".encode())
            runs.append(run(here.copy, here.home, "status"))
    finally:
        changed.write_bytes(original)

    assert min(one.seconds for one in runs) <= limit(reference.status_seconds)


@pytest.mark.parametrize("reference", REFERENCES, ids=lambda one: one.name)
def test_plan_from_one_starting_point(
    reference: Reference, indexed: dict[str, Indexed]
) -> None:
    here = indexed[reference.name]
    arguments = ("ask", "--plan", "--from", reference.start, QUESTION)
    run(here.copy, here.home, "status")

    runs = [run(here.copy, here.home, *arguments) for _ in range(TRIES)]

    assert min(one.seconds for one in runs) <= limit(reference.plan_seconds)
