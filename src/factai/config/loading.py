"""The configuration of the user, from its sources in their order of precedence."""

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from . import environment as environment_variables
from . import file, option
from .errors import Source
from .location import config_file
from .model import ModelSettings, settle
from .schema import ModelKeys


class Configuration:
    """What the user configured: every key is known and holds a value it admits."""

    def __init__(self, keys: ModelKeys, sources: Mapping[str, Source]) -> None:
        self._keys = keys
        self._sources = sources

    def model(self) -> ModelSettings:
        """Return the settings of the model; raise ConfigurationError if they are not whole.

        Only a command with a model asks: the others run without a model configured.
        """
        return settle(self._keys, self._sources)


def load(
    *,
    environment: Mapping[str, str],
    home: Path,
    model_option: str | None = None,
) -> Configuration:
    """Read the file of the user, the environment and the option that names the model.

    Raise ConfigurationError at the first key that is unknown or holds a wrong value.
    """
    weakest_first: list[tuple[Source, ModelKeys]] = []
    content = file.read(config_file(environment, home))
    if content is not None:
        weakest_first.append((Source.FILE, file.parse(content)))
    weakest_first.append((Source.ENVIRONMENT, environment_variables.read(environment)))
    if model_option is not None:
        weakest_first.append((Source.COMMAND_LINE, option.read(model_option)))
    return Configuration(*_merged(weakest_first))


def _merged(
    weakest_first: Sequence[tuple[Source, ModelKeys]],
) -> tuple[ModelKeys, dict[str, Source]]:
    values: dict[str, Any] = {}
    sources: dict[str, Source] = {}
    for source, keys in weakest_first:
        for key in ModelKeys.model_fields:
            value = getattr(keys, key)
            if value is not None:
                values[key] = value
                sources[key] = source
    # Already checked source by source: built without checking again.
    return ModelKeys.model_construct(**values), sources
