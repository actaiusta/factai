"""What went wrong, said in one or two lines with what to do; or the place of a fault."""

import hashlib
import os
import traceback
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from factai.config import ConfigProblem, ConfigurationError, ModelSettings, Source
from factai.corpus import (
    GitFailed,
    GitFolderRefusal,
    GitFolderRefused,
    NotARepository,
    RepositoryProblem,
    WorkingFileUnreadable,
)
from factai.providers import AdapterNotInstalled, ErrorKind
from factai.reading import ContextTooSmall, InputProblem, InputRefused
from factai.store import (
    ArchiveCorrupted,
    ArchiveFolderRefused,
    ArchiveInUse,
    ArchiveProblem,
    ArchiveTooNew,
    FolderRefusal,
    StoredTextDamaged,
)

from ..operations import (
    Failure,
    FolderNotUnit,
    KeyMissing,
    ModelRefused,
    NamesAmbiguous,
    NoSuchAnchor,
    NoSuchName,
    NoSuchUnit,
    NotADocument,
    NotForFindings,
    NotForMap,
    NotForShow,
    NotForWhy,
    UnitsAmbiguous,
)
from .log_file import LogFileRefusal, LogFileRefused

Message = tuple[str, ...]

_REPOSITORY = {
    RepositoryProblem.NO_GIT: (
        "git cannot be run.",
        "Install git, or put it on the PATH, and run the command again.",
    ),
    RepositoryProblem.NO_WORK_TREE: (
        "the folder is not inside a git repository with a working folder.",
        "Run factai inside one, or name one with -C.",
    ),
    RepositoryProblem.NO_COMMIT: (
        "the repository has no commit yet.",
        "Make a first commit, then run the command again.",
    ),
    RepositoryProblem.UNKNOWN_OBJECT_FORMAT: (
        "git names an object format factai does not know.",
        "factai reads repositories whose objects are named with sha1 or sha256.",
    ),
}
_GIT_FOLDER = {
    GitFolderRefusal.SYMBOLIC_LINK: "the git folder of the repository is a symbolic link.",
    GitFolderRefusal.DOES_NOT_LEAD_BACK: (
        "the .git of the repository leads to a git folder that does not lead back to it."
    ),
}
_ARCHIVE_FOLDER = {
    FolderRefusal.SYMBOLIC_LINK: "is a symbolic link",
    FolderRefusal.NOT_A_FOLDER: "is not a folder",
    FolderRefusal.OTHER_OWNER: "belongs to another user",
    FolderRefusal.GROUP_OR_OTHERS_CAN_WRITE: "can be written by other users",
    FolderRefusal.REPLACED: "was replaced while factai opened it",
}
_LOG_FILE = {
    LogFileRefusal.SYMBOLIC_LINK: "is a symbolic link",
    LogFileRefusal.NOT_A_REGULAR_FILE: "is not a regular file",
    LogFileRefusal.MORE_THAN_ONE_NAME: "has more than one name",
    LogFileRefusal.OTHER_OWNER: "belongs to another user",
}


def expected_message(error: Exception, configuration: Path) -> Message | None:
    """Return the message of a condition factai foresees, or None for a fault.

    ``configuration`` is the file of the configuration, for the messages that name it.
    """
    if isinstance(error, ConfigurationError):
        return _configuration(error, configuration)
    for kind, said in _SAID:
        if isinstance(error, kind):
            return said(error)
    return None


def interrupted_message(failure: Failure, settings: ModelSettings) -> Message:
    """What the provider did not do, and what to do: the observation is already written."""
    recorded = "the observation is recorded as interrupted."
    if failure.counted is not None:
        return (
            (
                f"the service counted {failure.counted:,} tokens of the about"
                f" {failure.estimated:,} sent: it cut the prompt."
            ),
            "Make the context of the service match model.context_tokens.",
        )
    if failure.kind is ErrorKind.RATE_LIMIT:
        return (
            "the provider still refused for too many requests after the new attempts.",
            f"Ask again later; {recorded}",
        )
    if failure.kind is ErrorKind.TIMEOUT:
        return (
            f"the model did not answer within model.timeout_s, {settings.timeout_s:,} seconds.",
            f"Raise model.timeout_s; {recorded}",
        )
    if failure.kind is ErrorKind.CONTEXT_OVERFLOW:
        return (
            "the provider refused the prompt as longer than the context of the model.",
            "Set model.context_tokens to the context the service gives the model.",
        )
    if failure.kind is ErrorKind.RESPONSE_TOO_LARGE:
        return (
            "the reply of the provider is larger than 256 KiB, and was not read.",
            "Lower model.max_output_tokens, or check the service.",
        )
    return (
        "the provider gave no reply after the new attempts.",
        f"Ask again later; {recorded}",
    )


def log_file_message(refused: LogFileRefused) -> Message:
    if refused.refusal is LogFileRefusal.NOT_OPENED:
        reason = f"cannot be opened ({os.strerror(refused.error or 0)})"
    else:
        reason = _LOG_FILE[refused.refusal]
    return (
        f"the file named by --log {reason}.",
        "Name a regular file of yours, or a new one.",
    )


def _not_a_repository(error: NotARepository) -> Message:
    return _REPOSITORY[error.problem]


def _git_folder(error: GitFolderRefused) -> Message:
    return (
        _GIT_FOLDER[error.refusal],
        "factai opens only a repository whose git folder is its own.",
    )


def _git_failed(error: GitFailed) -> Message:
    return (
        f"the command git {error.arguments[0]} ended with status {error.status}.",
        "Check the repository with git status, then run the command again.",
    )


def _unreadable_file(error: WorkingFileUnreadable) -> Message:
    return (
        f"a file of the working folder cannot be read: {os.fsdecode(error.path)}",
        "Let the user who runs factai read it, or have git ignore it.",
    )


def _archive_folder(error: ArchiveFolderRefused) -> Message:
    return (
        f"the folder {error.folder} {_ARCHIVE_FOLDER[error.refusal]}.",
        "The archive is kept only in folders of yours that only you can write to.",
    )


def _archive_too_new(error: ArchiveTooNew) -> Message:
    since = f", from version {error.readable_since}" if error.readable_since else ""
    return (
        f"the archive in {error.folder} was written by a later factai{since}.",
        "Update factai, or move that folder elsewhere: the next command makes a new archive.",
    )


def _archive_corrupted(error: ArchiveCorrupted) -> Message:
    if error.problem is ArchiveProblem.REMOVED_WHILE_OPENED:
        return (
            f"the archive in {error.folder} was removed each time factai opened it.",
            "Run the command again when no factai rm is running.",
        )
    return (
        f"the archive in {error.folder} is damaged or belongs to another repository.",
        "Move that folder elsewhere: the next command makes a new archive.",
    )


def _archive_in_use(error: ArchiveInUse) -> Message:
    return (
        "another factai command is using the archive.",
        "Run factai rm again when it ends.",
    )


def _text_damaged(error: StoredTextDamaged) -> Message:
    return (
        "a text kept in the archive of this repository is damaged.",
        "Remove the archive with factai rm: the next command makes a new one.",
    )


def _no_unit(error: NoSuchUnit) -> Message:
    return (
        "no unit of the state has a key that ends so.",
        "Write the end of a key from a boundary, such as Session.send; factai map lists the keys.",
    )


def _not_a_document(error: NotADocument) -> Message:
    # The path is not written: one that is not a document may hold control characters.
    files = sum(count for _, count in error.reasons)
    if files == 1:
        ((reason, _),) = error.reasons
        said = f"the file whose path ends so is not a document ({reason})."
    else:
        counted = ", ".join(f"{reason} {count}" for reason, count in error.reasons)
        said = f"{files} files whose path ends so are not documents ({counted})."
    return (
        said,
        "Only documents have units; factai status counts the files that are not.",
    )


def _folder_not_unit(error: FolderNotUnit) -> Message:
    return ("a folder is not a unit to show or read.", "List it with factai map.")


def _not_for_map(error: NotForMap) -> Message:
    return (
        "map takes a folder or a unit, by the end of its key.",
        "See factai map --help.",
    )


def _units_ambiguous(error: UnitsAmbiguous) -> Message:
    return (
        f"{error.count} units have a key that ends so; write one of these keys.",
        *_candidates(error.keys, error.count > len(error.keys)),
    )


def _no_name(error: NoSuchName) -> Message:
    return (
        "no name of the archive starts so.",
        "Write a name as factai writes it, such as F-abfe#2.",
    )


def _names_ambiguous(error: NamesAmbiguous) -> Message:
    return (
        "more than one name starts so; write one of these.",
        *_candidates(error.names, error.more),
    )


def _not_for_findings(error: NotForFindings) -> Message:
    return (
        "findings takes the name of an observation, O-….",
        "List the observations with factai findings.",
    )


def _not_for_show(error: NotForShow) -> Message:
    return ("show takes a unit, by the end of its key.", "See factai show --help.")


def _not_for_why(error: NotForWhy) -> Message:
    return (
        (
            "why takes a finding, an anchor of a finding, a claim or an observation,"
            " such as F-abfe or F-abfe#2."
        ),
        "See factai why --help.",
    )


def _no_anchor(error: NoSuchAnchor) -> Message:
    anchors = "1 anchor" if error.count == 1 else f"{error.count} anchors"
    return (
        f"the finding has {anchors}.",
        f"Write a number from 1 to {error.count} after #.",
    )


def _configuration(error: ConfigurationError, configuration: Path) -> Message:
    """Name the key and where it is written, never its value: it may be a key of a provider."""
    key = error.key or "a key"
    where = _written_in(error)
    problem = error.problem
    if problem is ConfigProblem.UNKNOWN_KEY:
        if error.source is Source.ENVIRONMENT:
            return (
                f"{key} names no key of the configuration.",
                "Remove it, or correct its name.",
            )
        return (
            f"{key}, {where}, is not a key of the configuration.",
            "Remove it, or correct its name.",
        )
    if problem is ConfigProblem.WRONG_VALUE:
        return (
            f"{key}, {where}, holds a value it does not admit.",
            "Write a value of its type, within its limits.",
        )
    if problem is ConfigProblem.MISSING_KEY:
        action = f"Write it in {configuration}, or set {_variable(key)}."
        if key == "model.timeout_s":
            action += " 600 seconds suit a graphics card, 1800 or more a processor."
        if key == "version":
            action = f"Write version: 1 in {configuration}."
        return (f"{key} is not set.", action)
    if problem is ConfigProblem.DUPLICATE_KEY:
        return (f"{key} is written twice in the configuration file.", "Keep one.")
    if problem is ConfigProblem.UNREADABLE_FILE:
        return (
            "the configuration file is not one YAML document of UTF-8 text.",
            f"Correct {configuration}.",
        )
    if problem is ConfigProblem.UNSUPPORTED_VERSION:
        return (
            "the configuration file is of a version this factai does not read.",
            "Write version: 1.",
        )
    if problem is ConfigProblem.NOT_FOR_PROVIDER:
        return (f"{key}, {where}, does not apply to the chosen provider.", "Remove it.")
    return (
        f"{key}, {where}, would send text unencrypted to {error.host}.",
        "Use https, or list the host in model.http_hosts.",
    )


def _written_in(error: ConfigurationError) -> str:
    if error.source is Source.ENVIRONMENT:
        return f"in {_variable(error.key or '')}"
    if error.source is Source.COMMAND_LINE:
        return "in --model"
    return "in the configuration file"


def _variable(key: str) -> str:
    """The environment variable of a dotted key: model.timeout_s is FACTAI_MODEL_TIMEOUT_S."""
    return "FACTAI_" + key.replace(".", "_").upper()


def _key_missing(error: KeyMissing) -> Message:
    return (
        f"{error.variable}, the key of {error.provider}, is not set.",
        "Set it, or see what would be read with --plan.",
    )


def _not_installed(error: AdapterNotInstalled) -> Message:
    return (
        f"the library of the provider {error.extra} is not installed.",
        f"Install factai[{error.extra}].",
    )


def _context_too_small(error: ContextTooSmall) -> Message:
    return (
        (
            f"model.context_tokens, {error.context:,}, does not hold the instructions,"
            f" {error.instructions:,} tokens, and the reply, {error.output_reserve:,}."
        ),
        "Raise model.context_tokens, or lower model.max_output_tokens.",
    )


_INPUT = {
    InputProblem.NO_QUESTION: "the question is empty.",
    InputProblem.QUESTION_TOO_LONG: "the question is longer than 4,000 characters.",
}


def _input_refused(error: InputRefused) -> Message:
    if error.problem in _INPUT:
        return (
            _INPUT[error.problem],
            "Write the question as the first argument of ask.",
        )
    if error.problem is InputProblem.NOT_A_TEXT:
        return (
            "the question holds bytes that are not text.",
            "Write it again in UTF-8.",
        )
    if error.problem is InputProblem.TOO_MANY_STARTING_POINTS:
        return ("more than 20 starting points.", "Name at most 20 with --from.")
    if error.problem is InputProblem.NO_STARTING_POINT:
        return ("ask needs a starting point.", "Name one with --from.")
    return _no_unit(NoSuchUnit())


def _model_refused(error: ModelRefused) -> Message:
    if error.kind is ErrorKind.AUTH:
        if error.variable is None:
            return (
                "the service of the model refused the request as not authorised.",
                "Name the variable that holds its key in model.key_env.",
            )
        return (
            f"the provider refused the key in {error.variable}.",
            f"Check that it is a valid key of {error.provider}.",
        )
    status = "" if error.status is None else f" (status {error.status})"
    return (
        f"the provider refused the request{status}.",
        "Check model.name and the other keys of the model.",
    )


def _candidates(names: tuple[str, ...], more: bool) -> Message:
    """Whole names, which written again name one thing; then whether there are more."""
    return (*(f"  {name}" for name in names), *(("  …",) if more else ()))


_SAID: tuple[tuple[type[Exception], Callable[..., Message]], ...] = (
    (NotARepository, _not_a_repository),
    (GitFolderRefused, _git_folder),
    (GitFailed, _git_failed),
    (WorkingFileUnreadable, _unreadable_file),
    (ArchiveFolderRefused, _archive_folder),
    (ArchiveTooNew, _archive_too_new),
    (ArchiveCorrupted, _archive_corrupted),
    (ArchiveInUse, _archive_in_use),
    (StoredTextDamaged, _text_damaged),
    (NoSuchUnit, _no_unit),
    (NotADocument, _not_a_document),
    (UnitsAmbiguous, _units_ambiguous),
    (NoSuchName, _no_name),
    (NamesAmbiguous, _names_ambiguous),
    (NotForShow, _not_for_show),
    (NotForMap, _not_for_map),
    (NotForFindings, _not_for_findings),
    (FolderNotUnit, _folder_not_unit),
    (NoSuchAnchor, _no_anchor),
    (NotForWhy, _not_for_why),
    (KeyMissing, _key_missing),
    (AdapterNotInstalled, _not_installed),
    (ContextTooSmall, _context_too_small),
    (InputRefused, _input_refused),
    (ModelRefused, _model_refused),
)


@dataclass(frozen=True)
class Fault:
    """A condition factai does not foresee: a name for it, and where it happened."""

    # The same fault, in the same code, has the same name on every machine.
    name: str
    detail: str


_CODE_OF_FACTAI = Path(__file__).resolve().parents[2]


def fault_of(error: BaseException) -> Fault:
    """Describe a fault by the types of its exceptions and the places in factai's code.

    The name comes from types and places alone. The message of an exception is kept only for factai's own, which hold no text of
    the corpus: another library may repeat the line it was reading.
    """
    described, signature = [], []
    for exception in _chain(error):
        kind = type(exception)
        signature.append(f"{kind.__module__}.{kind.__qualname__}")
        if kind.__module__.startswith("factai."):
            described.append(f"{signature[-1]}: {exception}")
        else:
            described.append(kind.__qualname__)
        for frame in traceback.extract_tb(exception.__traceback__):
            path = Path(frame.filename).resolve()
            if path.is_relative_to(_CODE_OF_FACTAI):
                place = path.relative_to(_CODE_OF_FACTAI.parent).as_posix()
                described.append(f"  {place}:{frame.lineno} in {frame.name}")
                signature.append(described[-1])
    name = hashlib.sha256("\n".join(signature).encode()).hexdigest()[:8]
    return Fault(name, "\n".join(described))


def _chain(error: BaseException) -> list[BaseException]:
    """The exception, then the one that caused it, and so on: the first cause last."""
    chain = [error]
    while True:
        last = chain[-1]
        cause = last.__cause__ or (
            None if last.__suppress_context__ else last.__context__
        )
        if cause is None or cause in chain:
            return chain
        chain.append(cause)
