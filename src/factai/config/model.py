"""The settings a command with a model works with, complete and consistent."""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum

from .address import ServiceAddress
from .errors import ConfigProblem, ConfigurationError, Source
from .schema import ModelKeys

# The time limit of a provider's own service; a service chosen by the user has none.
_OWN_SERVICE_TIMEOUT_S = 600


class Provider(Enum):
    """Which adapter talks to the model."""

    LOCAL = "local"
    ANTHROPIC = "anthropic"
    OPENAI = "openai"
    GEMINI = "gemini"


@dataclass(frozen=True)
class ModelSettings:
    """The model a command uses and the limits of every request to it."""

    provider: Provider
    name: str
    context_tokens: int
    # None: the output reserve of the reading applies.
    max_output_tokens: int | None
    # None: the provider takes none, and its service samples as it does by itself.
    temperature: float | None
    # None: the key is read from the variable of the adapter.
    key_env: str | None
    # None: the adapter calls the service of its provider.
    address: ServiceAddress | None
    timeout_s: int


def settle(keys: ModelKeys, sources: Mapping[str, Source]) -> ModelSettings:
    """Return the settings of the model, or stop at the key that is missing or misplaced."""
    if keys.provider is None:
        raise _missing("provider")
    if keys.name is None:
        raise _missing("name")
    if keys.context_tokens is None:
        raise _missing("context_tokens")
    provider = Provider(keys.provider)
    address: ServiceAddress | None
    if provider is Provider.LOCAL:
        address, timeout_s = _chosen_service(keys, sources)
    else:
        address, timeout_s = _own_service(keys, sources)
    return ModelSettings(
        provider=provider,
        name=keys.name,
        context_tokens=keys.context_tokens,
        max_output_tokens=keys.max_output_tokens,
        temperature=_temperature(provider, keys, sources),
        key_env=keys.key_env,
        address=address,
        timeout_s=timeout_s,
    )


def _temperature(
    provider: Provider, keys: ModelKeys, sources: Mapping[str, Source]
) -> float | None:
    if provider is Provider.ANTHROPIC:
        # Refused, not ignored: the user would believe the replies are sampled at
        # that value, and the service refuses a request that carries one.
        if keys.temperature is not None:
            raise ConfigurationError(
                ConfigProblem.NOT_FOR_PROVIDER,
                key="model.temperature",
                source=sources["temperature"],
            )
        return None
    if provider is Provider.GEMINI and keys.temperature is None:
        # Google advises its default for Gemini 3, and warns that a lower one can loop.
        return None
    # Negative zero is falsy too: the identity of a reading spells the temperature,
    # and zero must have one spelling.
    return keys.temperature or 0.0


def _chosen_service(
    keys: ModelKeys, sources: Mapping[str, Source]
) -> tuple[ServiceAddress, int]:
    address = keys.base_url
    if address is None:
        raise _missing("base_url")
    if keys.timeout_s is None:
        raise _missing("timeout_s")
    listed = address.host in (keys.http_hosts or ())
    if not (address.encrypted or address.loopback or listed):
        raise ConfigurationError(
            ConfigProblem.CLEARTEXT_ADDRESS,
            key="model.base_url",
            source=sources["base_url"],
            host=address.host,
        )
    return address, keys.timeout_s


def _own_service(keys: ModelKeys, sources: Mapping[str, Source]) -> tuple[None, int]:
    # Refused, not ignored: the user would believe the text goes to that address.
    for key in ("base_url", "http_hosts"):
        if getattr(keys, key) is not None:
            raise ConfigurationError(
                ConfigProblem.NOT_FOR_PROVIDER,
                key=f"model.{key}",
                source=sources[key],
            )
    return None, keys.timeout_s or _OWN_SERVICE_TIMEOUT_S


def _missing(key: str) -> ConfigurationError:
    return ConfigurationError(ConfigProblem.MISSING_KEY, key=f"model.{key}")
