"""Tests of the choice of the provider: its key comes from the environment, or it is not built."""

import sys

import pytest

from factai.config import ModelSettings
from factai.config import Provider as ServiceName
from factai.config.address import service_address
from factai.providers import AdapterNotInstalled, ErrorKind, ProviderError, provider_for

KEY = "sk-test-2f9a6c4e1b"


def settings(
    provider: ServiceName, key_env: str | None = None, address: str | None = None
) -> ModelSettings:
    return ModelSettings(
        provider=provider,
        name="m",
        context_tokens=4096,
        max_output_tokens=None,
        temperature=None,
        key_env=key_env,
        address=None if address is None else service_address(address),
        timeout_s=600,
    )


@pytest.mark.parametrize(
    ("provider", "variable"),
    [
        (ServiceName.ANTHROPIC, "ANTHROPIC_API_KEY"),
        (ServiceName.OPENAI, "OPENAI_API_KEY"),
        (ServiceName.GEMINI, "GEMINI_API_KEY"),
    ],
)
def test_provider_is_named_after_its_service_and_keeps_its_key_out_of_sight(
    provider: ServiceName, variable: str
) -> None:
    chosen = provider_for(settings(provider), {variable: KEY})

    assert chosen.name == provider.value
    assert KEY not in f"{chosen!r} {vars(chosen)!r}"


@pytest.mark.parametrize(
    ("provider", "key_env", "environment", "missing"),
    [
        (ServiceName.ANTHROPIC, None, {}, "ANTHROPIC_API_KEY"),
        (ServiceName.OPENAI, None, {"ANTHROPIC_API_KEY": KEY}, "OPENAI_API_KEY"),
        (ServiceName.OPENAI, None, {"OPENAI_API_KEY": ""}, "OPENAI_API_KEY"),
        (ServiceName.OPENAI, "TEAM_KEY", {"OPENAI_API_KEY": KEY}, "TEAM_KEY"),
        # The library of Google would take this one before its own: factai does not.
        (ServiceName.GEMINI, None, {"GOOGLE_API_KEY": KEY}, "GEMINI_API_KEY"),
        (ServiceName.LOCAL, "LOCAL_KEY", {}, "LOCAL_KEY"),
    ],
)
def test_key_missing_from_the_environment_is_known_before_anything_else_is_done(
    provider: ServiceName,
    key_env: str | None,
    environment: dict[str, str],
    missing: str,
) -> None:
    """The error names the variable to set: a command stops before reading the repository."""
    address = "http://localhost:11434/v1" if provider is ServiceName.LOCAL else None

    with pytest.raises(ProviderError) as failed:
        provider_for(settings(provider, key_env, address), environment)

    assert failed.value.kind is ErrorKind.AUTH
    assert failed.value.key_variable == missing


def test_service_chosen_by_the_user_needs_no_key() -> None:
    chosen = provider_for(
        settings(ServiceName.LOCAL, address="http://localhost:11434/v1"), {}
    )

    assert chosen.name == "local"


@pytest.mark.parametrize(
    ("provider", "library"),
    [
        (ServiceName.ANTHROPIC, "anthropic"),
        (ServiceName.OPENAI, "openai"),
        (ServiceName.GEMINI, "google.genai"),
        (ServiceName.GEMINI, "google"),
        (ServiceName.GEMINI, "httpx2"),
    ],
)
def test_adapter_whose_library_is_not_installed_says_which_extra_brings_it(
    provider: ServiceName, library: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delitem(
        sys.modules, f"factai.providers.adapters.{provider.value}", raising=False
    )
    # None in the table of the modules: the import fails as for a library not installed.
    monkeypatch.setitem(sys.modules, library, None)
    parent, _, child = library.rpartition(".")
    if parent in sys.modules:
        # A package keeps its modules as attributes: an import would find it there.
        monkeypatch.delattr(sys.modules[parent], child, raising=False)

    with pytest.raises(AdapterNotInstalled) as failed:
        provider_for(settings(provider), {f"{provider.value.upper()}_API_KEY": KEY})

    assert failed.value.extra == provider.value
