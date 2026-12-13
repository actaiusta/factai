"""The analysis of the documents of a state: each step once, within its time."""

from collections import deque
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from factai.packs import TEXT

from ..model import FormatReason
from ..structure import as_plain_text, to_text
from . import tasks
from .pool import Failure, Pool
from .tasks import Found, Obscured

_DETECT, _PARSE, _OBSCURE = "detect", "parse", "obscure"


@dataclass(frozen=True)
class Limits:
    """Seconds given to each step on one document."""

    format_s: float = 30.0
    detection_s: float = 10.0


@dataclass(frozen=True)
class Detection:
    """The reserved stretches of a text, or that they could not be found."""

    succeeded: bool
    found: tuple[Found, ...] = ()


@dataclass(frozen=True)
class Subject:
    """A document to analyse, with what was already computed of its content."""

    path: str
    text: str
    # The format its name says.
    format: str
    structure: str | None = None
    detection: Detection | None = None


@dataclass(frozen=True)
class Analysis:
    """What was computed of a document."""

    subject: Subject
    # The tree as the text that is kept; None when it is not to be kept anew.
    new_structure: str | None
    new_detection: Detection | None
    # None when the reserved text could not be found: the document is not readable.
    obscured: Obscured | None


class AnalysisFailed(Exception):
    """A document could not be hidden even as plain text: a fault of factai."""

    def __init__(self, path: str) -> None:
        super().__init__(path)
        self.path = path


@dataclass
class _Progress:
    subject: Subject
    structure: str | None
    detection: Detection | None
    new_structure: bool = False
    new_detection: bool = False
    as_plain_text: bool = False


def analyse(
    subjects: Sequence[Subject], limits: Limits, processes: int
) -> Iterator[Analysis]:
    """Analyse documents in processes of their own, yielding each as it is done.

    A format that fails or takes too long leaves its document as plain text; a
    detection that fails or takes too long leaves it not readable. The others go on.
    """
    if not subjects:
        return
    done: deque[Analysis] = deque()
    progress = [
        _Progress(subject, subject.structure, subject.detection) for subject in subjects
    ]
    jobs: Pool[tuple[int, str]] = Pool(processes)
    with jobs as pool:
        for index, one in enumerate(progress):
            text = one.subject.text
            if one.detection is None:
                pool.submit(
                    (index, _DETECT), tasks.detected, (text,), limits.detection_s
                )
            if one.structure is None and one.subject.format == TEXT.name:
                one.structure = to_text(as_plain_text(len(text)))
            elif one.structure is None:
                arguments = (text, one.subject.format)
                pool.submit((index, _PARSE), tasks.parsed, arguments, limits.format_s)
            _go_on(index, one, pool, limits, done)
        while pool.pending:
            (index, step), outcome = pool.next_outcome()
            one = progress[index]
            if step == _OBSCURE:
                _obscured(index, one, outcome, pool, limits, done)
            else:
                _computed(one, step, outcome)
                _go_on(index, one, pool, limits, done)
            while done:
                yield done.popleft()
    yield from done


def _computed(one: _Progress, step: str, outcome: object) -> None:
    if step == _DETECT:
        one.new_detection = True
        if isinstance(outcome, Failure):
            one.detection = Detection(succeeded=False)
        else:
            one.detection = Detection(True, tuple(outcome))  # type: ignore[arg-type]
        return
    one.new_structure = True
    if isinstance(outcome, Failure):
        one.structure = _plain_after_an_error(one.subject)
    else:
        one.structure = str(outcome)


def _go_on(
    index: int,
    one: _Progress,
    pool: Pool[tuple[int, str]],
    limits: Limits,
    done: deque[Analysis],
) -> None:
    """Start the last step of a document, once the two it depends on are known."""
    if one.detection is None or one.structure is None:
        return
    if not one.detection.succeeded:
        done.append(_analysis(one, None))
        return
    subject = one.subject
    arguments = (subject.text, subject.path, one.structure, list(one.detection.found))
    # Names are made by the format, on its time: a title can take as long as a text.
    pool.submit((index, _OBSCURE), tasks.obscured, arguments, limits.format_s)


def _obscured(
    index: int,
    one: _Progress,
    outcome: object,
    pool: Pool[tuple[int, str]],
    limits: Limits,
    done: deque[Analysis],
) -> None:
    if isinstance(outcome, Obscured):
        done.append(_analysis(one, outcome))
    elif one.as_plain_text:
        raise AnalysisFailed(one.subject.path)
    else:
        # The format failed on the names: the document is read again as plain text.
        one.as_plain_text = True
        one.new_structure = True
        one.structure = _plain_after_an_error(one.subject)
        _go_on(index, one, pool, limits, done)


def _plain_after_an_error(subject: Subject) -> str:
    return to_text(as_plain_text(len(subject.text), FormatReason.ERROR))


def _analysis(one: _Progress, obscured: Obscured | None) -> Analysis:
    return Analysis(
        subject=one.subject,
        new_structure=one.structure if one.new_structure else None,
        new_detection=one.detection if one.new_detection else None,
        obscured=obscured,
    )
