"""The configuration file of the user."""

from pathlib import Path

import yaml
from pydantic import ValidationError

from .errors import ConfigProblem, ConfigurationError, Source, shown_key
from .schema import FileDocument, ModelKeys, refusal

SUPPORTED_VERSION = 1


def read(file: Path) -> bytes | None:
    """Return the content of the file, or None if the user has not written one."""
    try:
        return file.read_bytes()
    except FileNotFoundError:
        return None
    except OSError:
        raise _unreadable() from None


def parse(content: bytes) -> ModelKeys:
    """Return the keys of the model the file sets."""
    document = _document(content)
    if not isinstance(document, dict):
        raise _unreadable()
    try:
        written = FileDocument.model_validate(document)
    except ValidationError as error:
        raise refusal(error, Source.FILE) from None
    if written.version is None:
        raise _about_version(ConfigProblem.MISSING_KEY)
    if written.version != SUPPORTED_VERSION:
        raise _about_version(ConfigProblem.UNSUPPORTED_VERSION)
    return written.model or ModelKeys()


def _document(content: bytes) -> object:
    # The safe loader builds only mappings, lists and scalars: a tag that names a
    # Python object is an error, not a call.
    try:
        loader = yaml.SafeLoader(content.decode("utf-8"))
    except UnicodeDecodeError:
        raise _unreadable() from None
    try:
        root = loader.get_single_node()
        if root is None:
            return {}
        _refuse_keys_written_twice(root)
        return loader.construct_document(root)
    except (yaml.YAMLError, ValueError, RecursionError):
        # ValueError: a date or a number that cannot exist. RecursionError: brackets
        # nested too deep. Not chained: the reader quotes the line it stopped at.
        raise _unreadable() from None
    finally:
        loader.dispose()


def _refuse_keys_written_twice(root: yaml.Node) -> None:
    """The reader would keep the last one in silence."""
    pending: list[tuple[yaml.Node, tuple[str, ...]]] = [(root, ())]
    # An alias gives the same node again: each one is looked at once.
    looked_at: set[int] = set()
    while pending:
        node, path = pending.pop()
        if not isinstance(node, yaml.MappingNode) or id(node) in looked_at:
            continue
        looked_at.add(id(node))
        written: set[str] = set()
        for key, value in node.value:
            if not isinstance(key, yaml.ScalarNode):
                continue
            if key.value in written:
                raise ConfigurationError(
                    ConfigProblem.DUPLICATE_KEY,
                    key=shown_key((*path, key.value)),
                    source=Source.FILE,
                )
            written.add(key.value)
            pending.append((value, (*path, key.value)))


def _unreadable() -> ConfigurationError:
    return ConfigurationError(ConfigProblem.UNREADABLE_FILE, source=Source.FILE)


def _about_version(problem: ConfigProblem) -> ConfigurationError:
    return ConfigurationError(problem, key="version", source=Source.FILE)
