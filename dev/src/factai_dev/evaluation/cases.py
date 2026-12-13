"""The cases of the evaluation: files written by hand, read and checked."""

import re
from dataclasses import dataclass
from pathlib import Path

import yaml

_FIELDS = frozenset(
    {
        "format",
        "id",
        "set",
        "corpus",
        "lens",
        "input",
        "type",
        "exercises",
        "notes",
        "author",
        "reviewer",
    }
)
_SETS = ("dev", "control")
_TYPES = (
    "where",
    "impact",
    "why",
    "consistency",
    "security",
    "configuration",
    "overview",
)
# What a case puts to the test beyond its question, so that every one is in the cases.
EXERCISES = ("conditions", "show", "precise_quote", "long_answer", "absent")
_ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
_REVISION = re.compile(r"[0-9a-f]{40}")


class CaseRefused(Exception):
    """A file that is not a case of this version, and the field that makes it so."""

    def __init__(self, path: Path, field: str) -> None:
        super().__init__(field)
        self.path = path
        self.field = field


@dataclass(frozen=True)
class Case:
    id: str
    set: str
    url: str
    revision: str
    question: str
    starting_points: tuple[str, ...]
    type: str
    exercises: tuple[str, ...]
    notes: str
    author: str
    reviewer: str


def read_cases(path: Path) -> tuple[Case, ...]:
    """Read a case file, or every `.yml` file of a folder and of the folders in it.

    They are read in the order of their paths.

    Raises CaseRefused.
    """
    files = sorted(path.rglob("*.yml")) if path.is_dir() else [path]
    if not files:
        raise CaseRefused(path, "a case")
    cases = tuple(_case(file) for file in files)
    seen: set[str] = set()
    for file, case in zip(files, cases, strict=True):
        if case.id in seen:
            raise CaseRefused(file, "id")
        seen.add(case.id)
    return cases


def _case(file: Path) -> Case:
    try:
        data = yaml.safe_load(file.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError):
        raise CaseRefused(file, "the file") from None
    if not isinstance(data, dict):
        raise CaseRefused(file, "the file")
    if "plant" in data:
        # A case of injection: its measure waits for a later version.
        raise CaseRefused(file, "plant")
    unknown = sorted(str(key) for key in data if key not in _FIELDS)
    if unknown:
        raise CaseRefused(file, unknown[0])
    if data.get("format") != 1:
        raise CaseRefused(file, "format")
    if data.get("lens") != "investigate":
        raise CaseRefused(file, "lens")
    corpus, given = data.get("corpus"), data.get("input")
    if not isinstance(corpus, dict) or set(corpus) != {"url", "revision"}:
        raise CaseRefused(file, "corpus")
    if not isinstance(given, dict) or set(given) != {"kind", "question", "from"}:
        raise CaseRefused(file, "input")
    if given["kind"] != "question":
        raise CaseRefused(file, "input.kind")
    starting = given["from"]
    if (
        not isinstance(starting, list)
        or not starting
        or not all(isinstance(one, str) and one for one in starting)
    ):
        raise CaseRefused(file, "input.from")
    exercises = data.get("exercises")
    if (
        not isinstance(exercises, list)
        or not all(isinstance(one, str) and one in EXERCISES for one in exercises)
        or len(set(exercises)) != len(exercises)
    ):
        raise CaseRefused(file, "exercises")
    return Case(
        id=_matching(file, data, "id", _ID),
        set=_one_of(file, data, "set", _SETS),
        url=_text(file, corpus, "corpus.url", "url"),
        revision=_matching(file, corpus, "corpus.revision", _REVISION, "revision"),
        question=_text(file, given, "input.question", "question"),
        starting_points=tuple(starting),
        type=_one_of(file, data, "type", _TYPES),
        exercises=tuple(exercises),
        notes=_text(file, data, "notes"),
        author=_text(file, data, "author"),
        reviewer=_text(file, data, "reviewer"),
    )


def _text(file: Path, data: dict[str, object], field: str, key: str = "") -> str:
    value = data.get(key or field)
    if not isinstance(value, str) or not value.strip():
        raise CaseRefused(file, field)
    return value


def _matching(
    file: Path,
    data: dict[str, object],
    field: str,
    form: re.Pattern[str],
    key: str = "",
) -> str:
    value = _text(file, data, field, key)
    if not form.fullmatch(value):
        raise CaseRefused(file, field)
    return value


def _one_of(
    file: Path, data: dict[str, object], field: str, values: tuple[str, ...]
) -> str:
    value = _text(file, data, field)
    if value not in values:
        raise CaseRefused(file, field)
    return value
