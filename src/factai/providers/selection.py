"""The provider a command works with, from the settings of the model."""

import time
from collections.abc import Callable, Mapping

from factai.config import ModelSettings
from factai.config import Provider as Service

from .api import Provider
from .errors import AdapterNotInstalled, ErrorKind, ProviderError
from .retrying import Attempt, RetryingProvider

# Where the key of each provider is read from, unless the settings name another.
_KEY_VARIABLES = {
    Service.ANTHROPIC: "ANTHROPIC_API_KEY",
    Service.OPENAI: "OPENAI_API_KEY",
    Service.GEMINI: "GEMINI_API_KEY",
}

# The modules each adapter imports from the libraries its extra installs.
_LIBRARIES = {
    Service.ANTHROPIC: ("anthropic",),
    Service.OPENAI: ("openai",),
    Service.GEMINI: ("google.genai", "httpx2"),
}


def provider_for(
    settings: ModelSettings,
    environment: Mapping[str, str],
    *,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> Provider:
    """Return the provider of the configured model, without calling it.

    Raises ProviderError when the key is not in the environment, and
    AdapterNotInstalled when the adapter needs an extra that is not installed.
    """
    key = _key(settings, environment)
    return RetryingProvider(
        settings.provider.value,
        _attempt(settings, key),
        timeout_s=settings.timeout_s,
        clock=clock,
        sleep=sleep,
    )


def key_variable(settings: ModelSettings) -> str | None:
    """Return the environment variable the key of the provider is read from, if it has one."""
    return settings.key_env or _KEY_VARIABLES.get(settings.provider)


def _key(settings: ModelSettings, environment: Mapping[str, str]) -> str | None:
    """Return the key of the provider: it is read from the environment and nowhere else."""
    variable = key_variable(settings)
    if variable is None:
        # A service chosen by the user may ask for no key.
        return None
    key = environment.get(variable, "")
    if not key:
        raise ProviderError(ErrorKind.AUTH, key_variable=variable)
    return key


def _attempt(settings: ModelSettings, key: str | None) -> Attempt:
    if settings.provider is Service.LOCAL:
        from .adapters.local import LocalService

        if settings.address is None:
            raise ValueError("a local model has the address of its service")
        return LocalService(settings.address, settings.name, key)
    if key is None:
        raise ValueError("the service of a provider asks for a key")
    try:
        if settings.provider is Service.ANTHROPIC:
            from .adapters.anthropic import AnthropicService

            return AnthropicService(settings.name, key)
        if settings.provider is Service.GEMINI:
            from .adapters.gemini import GeminiService

            return GeminiService(settings.name, key)
        from .adapters.openai import OpenAIService

        return OpenAIService(settings.name, key)
    except ModuleNotFoundError as error:
        if not _missing_library(error.name, _LIBRARIES[settings.provider]):
            raise
        raise AdapterNotInstalled(settings.provider.value) from None


def _missing_library(missing: str | None, libraries: tuple[str, ...]) -> bool:
    """Tell whether the module not found is a library of the extra, or a package above one."""
    return missing is not None and any(
        library == missing or library.startswith(f"{missing}.") for library in libraries
    )
