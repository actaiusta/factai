"""What every test may use: the files a piece of code opens, and a repository made on the spot."""

import contextlib
import dataclasses
import errno
import io
import json
import os
import subprocess
import sys
from collections.abc import Callable, Iterable, Iterator, Sequence
from datetime import UTC, datetime
from pathlib import Path

import pytest

from factai import findings, knowledge, reading
from factai.config import ModelSettings, Provider, ServiceAddress
from factai.corpus import (
    Git,
    Repository,
    ShownText,
    State,
    StateReader,
    Unit,
    index,
    open_repository,
)
from factai.interfaces import Surroundings
from factai.interfaces.cli import Program, Streams, run
from factai.lenses import Lens, investigate
from factai.providers import (
    CompletionResponse,
    FinishReason,
    ProviderError,
    ScriptedProvider,
)
from factai.providers import (
    Provider as ModelProvider,
)
from factai.store import Archive, open_archive

_LISTS: list[list[object]] = []


def _note_opened(event: str, arguments: tuple[object, ...]) -> None:
    if event == "open":
        for opened in _LISTS:
            opened.append(arguments[0])


# An audit hook cannot be removed: it is added once, and notes only while a test asks.
sys.addaudithook(_note_opened)


@pytest.fixture
def opened_files() -> Iterator[list[object]]:
    """The paths opened while the test runs, in any way Python opens a file."""
    opened: list[object] = []
    _LISTS.append(opened)
    yield opened
    _LISTS.remove(opened)


# The same people and dates in every repository: the same content gives the same commit.
_IDENTITY = {
    "GIT_AUTHOR_NAME": "Anna",
    "GIT_AUTHOR_EMAIL": "anna@example.org",
    "GIT_AUTHOR_DATE": "2026-01-02T03:04:05+00:00",
    "GIT_COMMITTER_NAME": "Anna",
    "GIT_COMMITTER_EMAIL": "anna@example.org",
    "GIT_COMMITTER_DATE": "2026-01-02T03:04:05+00:00",
}


class Checkout:
    """A repository in a folder of the test, untouched by the configuration of the machine."""

    def __init__(self, root: Path, home: Path, data: Path) -> None:
        self.root = root
        self.home = home
        self.data = data
        # What factai is started with: the environment of a user, and nothing of git.
        self.environment = {"PATH": os.environ["PATH"], "HOME": str(home)}
        self.moment = datetime(2026, 11, 14, 9, 30, tzinfo=UTC)
        self.processes = 2

    def git(self, *arguments: str, folder: Path | None = None) -> bytes:
        """Run git as a developer would, to prepare the repository of a test."""
        done = subprocess.run(  # noqa: S603 - the arguments of a test
            ("git", "-c", "commit.gpgsign=false", "-c", "protocol.file.allow=always", *arguments),  # noqa: S607
            cwd=folder or self.root,
            env={**self.environment, **_IDENTITY, "GIT_CONFIG_NOSYSTEM": "1"},
            check=True,
            capture_output=True,
        )  # fmt: skip
        return done.stdout

    def write(self, path: str, content: str | bytes) -> Path:
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            file.write_bytes(content)
        else:
            file.write_bytes(content.encode("utf-8"))
        return file

    def commit(self) -> str:
        """Commit everything in the working folder and return the commit."""
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", "a commit")
        return self.git("rev-parse", "HEAD").decode().strip()

    @property
    def factai_git(self) -> Git:
        return Git(self.environment)

    def repository(self) -> Repository:
        return open_repository(self.root, self.factai_git)

    def archive(self) -> Archive:
        return open_archive(
            self.repository().git_common_dir,
            environment={"XDG_DATA_HOME": str(self.data)},
            home=Path("/nonexistent"),
            user_id=os.getuid(),
            created_by="0.1.0",
        )

    def index(self, **options: object) -> State:
        options.setdefault("processes", self.processes)
        with self.archive() as archive:
            return index(  # type: ignore[arg-type]
                self.repository(),
                archive,
                self.factai_git,
                now=lambda: self.moment,
                **options,
            )

    @contextlib.contextmanager
    def reader(self, state: State) -> Iterator[StateReader]:
        with self.archive() as archive:
            yield StateReader(state, archive)

    def units(self, state: State, path: str) -> tuple[Unit, ...]:
        with self.reader(state) as reader:
            return reader.units(path)

    def text(self, state: State, key: str) -> ShownText:
        with self.reader(state) as reader:
            unit = reader.unit(key)
            assert unit is not None
            return reader.text(unit)

    def kept_bytes(self) -> bytes:
        """Return everything the archive holds, with its stored texts decompressed."""
        import zstandard

        kept = []
        for file in sorted(self.data.rglob("*")):
            if not file.is_file():
                continue
            content = file.read_bytes()
            kept.append(content)
            if "blobs" in file.parts:
                kept.append(zstandard.ZstdDecompressor().decompress(content))
        return b"\n".join(kept)


@pytest.fixture
def new_checkout(tmp_path: Path) -> Callable[..., Checkout]:
    """Make a repository with no commit; each has its own folder, all share home and data."""
    home = tmp_path / "home"
    home.mkdir()
    made = []

    def make(*options: str, name: str | None = None) -> Checkout:
        root = tmp_path / (name or f"repository-{len(made)}")
        root.mkdir()
        checkout = Checkout(root, home, tmp_path / f"data-{len(made)}")
        checkout.git("init", "-q", "-b", "main", *options)
        made.append(checkout)
        return checkout

    return make


@pytest.fixture(scope="session")
def names_beyond_utf8(tmp_path_factory: pytest.TempPathFactory) -> bool:
    """Say whether the file system takes a name that is not UTF-8: that of macOS does not."""
    folder = os.fsencode(tmp_path_factory.mktemp("names"))
    try:
        descriptor = os.open(folder + b"/caf\xe9", os.O_WRONLY | os.O_CREAT, 0o600)
    except OSError as refused:
        if refused.errno != errno.EILSEQ:
            raise
        return False
    os.close(descriptor)
    return True


@pytest.fixture
def checkout(new_checkout: Callable[..., Checkout]) -> Checkout:
    return new_checkout()


# What the tests of the reading and of the findings share: an indexed repository,
# a model, replies written beforehand.
MOMENT = datetime(2026, 11, 15, 10, 0, tzinfo=UTC)
VERSION = "0.1.0"
Reply = str | CompletionResponse | ProviderError


def model(
    context_tokens: int = 32768,
    max_output_tokens: int | None = None,
    provider: Provider = Provider.LOCAL,
    temperature: float | None = 0.0,
) -> ModelSettings:
    local = provider is Provider.LOCAL
    return ModelSettings(
        provider=provider,
        name="test-model",
        context_tokens=context_tokens,
        max_output_tokens=max_output_tokens,
        temperature=temperature,
        key_env=None,
        address=ServiceAddress("http://localhost:1/v1", "localhost", False, True)
        if local
        else None,
        timeout_s=600,
    )


def answer(*claims: object) -> str:
    """A reply that follows the contract."""
    return json.dumps({"answer": {"claims": list(claims)}})


def scripted(replies: Iterable[Reply]) -> ScriptedProvider:
    return ScriptedProvider(
        CompletionResponse(reply, FinishReason.STOP, "stop")
        if isinstance(reply, str)
        else reply
        for reply in replies
    )


class Clock:
    """A clock that moves only when a request is answered: every run lasts the same."""

    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        self.now += 0.25
        return self.now


class Indexed:
    """A repository of the test, indexed, with its archive open."""

    def __init__(self, checkout: Checkout, state: State, archive: Archive) -> None:
        self.checkout = checkout
        self.state = state
        self.archive = archive
        self.moment = MOMENT
        self.reader = StateReader(state, archive)

    def plan(
        self,
        question: str,
        starting_points: Sequence[str],
        *,
        lens: Lens | None = None,
        settings: ModelSettings | None = None,
    ) -> reading.Plan:
        return reading.plan(
            question,
            starting_points,
            state=self.state,
            reader=self.reader,
            lens=lens or investigate(),
            model=settings or model(),
        )

    def observe(
        self,
        question: str,
        starting_points: Sequence[str],
        replies: Iterable[Reply] = (),
        *,
        lens: Lens | None = None,
        settings: ModelSettings | None = None,
    ) -> tuple[reading.Observed, ScriptedProvider]:
        provider = scripted(replies)
        planned = self.plan(question, starting_points, lens=lens, settings=settings)
        observed = reading.observe(
            planned, provider, state=self.state, reader=self.reader, clock=Clock()
        )
        return observed, provider

    def record(self, observed: reading.Observed) -> reading.Observation:
        reading.keep_texts(self.archive.texts, observed)
        with self.archive.database.transaction() as connection:
            return reading.write(
                connection, observed, created_at=MOMENT, factai_version=VERSION
            )

    def shown(self, observed: reading.Observed) -> list[findings.ShownReading]:
        """Return the readings of an observation as the anchoring takes them."""
        return list(
            knowledge.shown_readings(observed.record, observed.texts.__getitem__)
        )

    def anchor(self, observed: reading.Observed) -> findings.Anchored:
        """Anchor the last reply of an observation, as the knowledge does."""
        return knowledge.anchored(observed, state=self.state, reader=self.reader)

    def accumulate(
        self, observed: reading.Observed
    ) -> tuple[reading.Observation, findings.Anchored]:
        """Write an observation with its claims and findings, in one transaction."""
        accumulated = knowledge.accumulate(
            self.archive,
            observed,
            state=self.state,
            reader=self.reader,
            created_at=self.moment,
            factai_version=VERSION,
        )
        return accumulated.observation, accumulated.anchored

    def standing(self) -> knowledge.Standing:
        """Return how every observation of the archive stands in the state."""
        return knowledge.standing_in(self.archive, self.state, self.reader)

    def kept(self) -> bytes:
        """Return everything the archive holds, stored texts decompressed."""
        return bytes(self.checkout.kept_bytes())


class Indexing:
    """Makes the indexed repository of a test from the files it is given."""

    # What a test needs beside a repository: test files cannot import one another.
    answer = staticmethod(answer)
    model = staticmethod(model)
    moment = MOMENT

    def __init__(self, checkout: Checkout) -> None:
        self._checkout = checkout
        self._open: list[Archive] = []

    def __call__(
        self, files: dict[str, str | bytes] | None = None, **options: object
    ) -> Indexed:
        """Write the files, commit if there is something new to commit, and index."""
        for path, content in (files or {}).items():
            self._checkout.write(path, content)
        if files is not None:
            self._checkout.commit()
        state = self._checkout.index(**options)
        archive = self._checkout.archive()
        self._open.append(archive)
        return Indexed(self._checkout, state, archive)

    def close(self) -> None:
        for archive in self._open:
            archive.close()


@pytest.fixture
def indexing(checkout: Checkout) -> Iterator[Indexing]:
    made = Indexing(checkout)
    yield made
    made.close()


# What the tests of the commands share: `factai` run in this process, on the repository
# of the test, with the archive in its data folder.
class TerminalText(io.StringIO):
    """Text written to what says it is a terminal."""

    def isatty(self) -> bool:
        return True


@dataclasses.dataclass(frozen=True)
class Ran:
    code: int
    out: str
    err: str


# A model on this machine, for the commands that ask one: nothing reaches it, the
# replies of a test are given by a script.
MODEL_ENVIRONMENT = {
    "FACTAI_MODEL_PROVIDER": "local",
    "FACTAI_MODEL_NAME": "test-model",
    "FACTAI_MODEL_CONTEXT_TOKENS": "32768",
    "FACTAI_MODEL_BASE_URL": "http://localhost:1/v1",
    "FACTAI_MODEL_TIMEOUT_S": "600",
}


class Factai:
    """Runs `factai` with the arguments of a test, as a user would in the repository."""

    model_environment = MODEL_ENVIRONMENT
    answer = staticmethod(answer)
    scripted = staticmethod(scripted)

    def __init__(self, checkout: Checkout, program: Program | None = None) -> None:
        self._checkout = checkout
        self._program = program

    def __call__(
        self,
        *arguments: str,
        environment: dict[str, str] | None = None,
        terminal: bool = False,
        folder: Path | None = None,
        out: io.StringIO | None = None,
        replies: Iterable[Reply] | None = None,
        provider: ModelProvider | None = None,
        stdin: io.StringIO | None = None,
    ) -> Ran:
        """Run factai; with replies or a provider, the model is that and no service.

        Without either, the provider is chosen as for a user, from the settings.
        """
        out = out or (TerminalText() if terminal else io.StringIO())
        err = io.StringIO()
        surroundings = Surroundings(
            environment={
                **self._checkout.environment,
                "XDG_DATA_HOME": str(self._checkout.data),
                **(environment or {}),
            },
            home=self._checkout.home,
            user_id=os.getuid(),
            working_folder=folder or self._checkout.root,
            now=lambda: self._checkout.moment,
            version=VERSION,
            processes=self._checkout.processes,
            clock=Clock(),
        )
        if replies is not None:
            provider = scripted(replies)
        if provider is not None:
            given = provider
            surroundings = dataclasses.replace(
                surroundings, providers=lambda settings, environment: given
            )
        if self._program is None:
            code = run(list(arguments), surroundings, Streams(out, err, stdin))
        else:
            code = run(
                list(arguments), surroundings, Streams(out, err, stdin), self._program
            )
        return Ran(code, out.getvalue(), err.getvalue())


@pytest.fixture
def factai(checkout: Checkout) -> Factai:
    return Factai(checkout)


@pytest.fixture
def factai_dev(checkout: Checkout) -> Factai:
    """Runs `factai-dev`, the tools for developers: installed by the development environment only."""
    # Imported here: the tests that run it are not published, the others run without it.
    from factai_dev import PROGRAM

    return Factai(checkout, PROGRAM)
