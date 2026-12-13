"""Tests of the settings a command with a model receives, and of where its text may go."""

import math
from collections.abc import Mapping
from pathlib import Path

import pytest
import yaml

from factai.config import (
    ConfigProblem,
    ConfigurationError,
    ModelSettings,
    Provider,
    ServiceAddress,
    Source,
    load,
)

LOCAL = {
    "provider": "local",
    "name": "qwen2.5-coder:7b",
    "context_tokens": 32768,
    "base_url": "http://localhost:11434/v1",
    "timeout_s": 1800,
}
ANTHROPIC = {"provider": "anthropic", "name": "claude-sonnet", "context_tokens": 200000}
GEMINI = {"provider": "gemini", "name": "gemini-pro", "context_tokens": 1048576}


def write(home: Path, **model: object) -> None:
    file = home / ".config" / "factai" / "config.yml"
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(yaml.safe_dump({"version": 1, "model": model}))


def model(home: Path, variables: Mapping[str, str] | None = None) -> ModelSettings:
    return load(environment=variables or {}, home=home).model()


def without(keys: Mapping[str, object], key: str) -> dict[str, object]:
    return {name: value for name, value in keys.items() if name != key}


def test_service_of_the_provider_gets_the_defaults(home: Path) -> None:
    write(home, **ANTHROPIC)

    assert model(home) == ModelSettings(
        provider=Provider.ANTHROPIC,
        name="claude-sonnet",
        context_tokens=200000,
        max_output_tokens=None,
        temperature=None,
        key_env=None,
        address=None,
        timeout_s=600,
    )


def test_time_limit_written_for_the_service_of_a_provider_replaces_the_default(
    home: Path,
) -> None:
    write(home, **ANTHROPIC, timeout_s=120)

    assert model(home).timeout_s == 120


@pytest.mark.parametrize(
    ("keys", "missing"),
    [
        ({}, "model.provider"),
        (without(ANTHROPIC, "provider"), "model.provider"),
        (without(ANTHROPIC, "name"), "model.name"),
        (without(ANTHROPIC, "context_tokens"), "model.context_tokens"),
        (without(LOCAL, "base_url"), "model.base_url"),
        (without(LOCAL, "timeout_s"), "model.timeout_s"),
    ],
)
def test_command_with_a_model_stops_at_the_key_it_lacks(
    home: Path, keys: dict[str, object], missing: str
) -> None:
    """A service chosen by the user has no time limit that suits every machine."""
    write(home, **keys)
    configuration = load(environment={}, home=home)

    with pytest.raises(ConfigurationError) as caught:
        configuration.model()

    assert (caught.value.problem, caught.value.key, caught.value.source) == (
        ConfigProblem.MISSING_KEY,
        missing,
        None,
    )


@pytest.mark.parametrize("provider", ["anthropic", "openai", "gemini"])
@pytest.mark.parametrize(
    ("key", "value", "text"),
    [
        ("base_url", "https://proxy.example/v1", "https://proxy.example/v1"),
        ("http_hosts", ["ollama"], "ollama"),
    ],
)
def test_key_of_the_local_service_is_refused_with_another_provider(
    home: Path, provider: str, key: str, value: object, text: str
) -> None:
    """An address that is ignored would let the user believe the text goes there."""
    write(home, **{**ANTHROPIC, "provider": provider, key: value})
    with pytest.raises(ConfigurationError) as from_file:
        model(home)

    write(home, **{**ANTHROPIC, "provider": provider})
    with pytest.raises(ConfigurationError) as from_environment:
        model(home, {f"FACTAI_MODEL_{key.upper()}": text})

    assert [
        (error.problem, error.key, error.source)
        for error in (from_file.value, from_environment.value)
    ] == [
        (ConfigProblem.NOT_FOR_PROVIDER, f"model.{key}", Source.FILE),
        (ConfigProblem.NOT_FOR_PROVIDER, f"model.{key}", Source.ENVIRONMENT),
    ]


@pytest.mark.parametrize(
    ("base_url", "http_hosts", "host", "loopback"),
    [
        ("http://localhost:11434/v1", [], "localhost", True),
        ("http://LOCALHOST:11434/v1", [], "localhost", True),
        ("http://127.0.0.1:8080", [], "127.0.0.1", True),
        ("http://127.8.9.10/v1", [], "127.8.9.10", True),
        ("http://[::1]:11434/v1", [], "::1", True),
        ("http://ollama:11434/v1", ["ollama"], "ollama", False),
        ("http://Ollama:11434/v1", ["gpu1", "OLLAMA"], "ollama", False),
        (
            "http://my_service.internal/v1",
            ["my_service.internal"],
            "my_service.internal",
            False,
        ),
        ("http://192.168.1.20:8000/v1", ["192.168.1.20"], "192.168.1.20", False),
        ("http://[fd00::10]:8000/v1", ["FD00::10"], "fd00::10", False),
    ],
)
def test_cleartext_address_is_admitted_to_this_machine_and_to_listed_hosts(
    home: Path, base_url: str, http_hosts: list[str], host: str, loopback: bool
) -> None:
    write(home, **{**LOCAL, "base_url": base_url, "http_hosts": http_hosts})

    assert model(home).address == ServiceAddress(
        url=base_url, host=host, encrypted=False, loopback=loopback
    )


@pytest.mark.parametrize(
    ("base_url", "http_hosts", "host"),
    [
        ("http://ollama:11434/v1", [], "ollama"),
        ("http://ollama:11434/v1", ["gpu1"], "ollama"),
        ("http://ollama.internal/v1", ["ollama"], "ollama.internal"),
        ("http://localhost.example.com/v1", [], "localhost.example.com"),
        ("http://localhost./v1", [], "localhost."),
        ("http://127.0.0.1.example.com/v1", [], "127.0.0.1.example.com"),
        ("http://128.0.0.1/v1", [], "128.0.0.1"),
        ("http://127.1/v1", [], "127.1"),
        ("http://0177.0.0.1/v1", [], "0177.0.0.1"),
        ("http://2130706433/v1", [], "2130706433"),
        ("http://0x7f.0.0.1/v1", [], "0x7f.0.0.1"),
        ("http://[::ffff:127.0.0.1]/v1", [], "::ffff:127.0.0.1"),
        ("http://[0:0:0:0:0:0:0:1]/v1", [], "0:0:0:0:0:0:0:1"),
        ("http://[fd00::10]/v1", ["fd00:0:0:0:0:0:0:10"], "fd00::10"),
        ("http://[::2]/v1", [], "::2"),
    ],
)
def test_cleartext_address_to_any_other_host_is_refused_and_names_the_host(
    home: Path, base_url: str, http_hosts: list[str], host: str
) -> None:
    """Text and key would cross the network in clear: the name written decides, not DNS."""
    write(home, **{**LOCAL, "base_url": base_url, "http_hosts": http_hosts})
    configuration = load(environment={}, home=home)

    with pytest.raises(ConfigurationError) as caught:
        configuration.model()

    assert (
        caught.value.problem,
        caught.value.key,
        caught.value.source,
        caught.value.host,
    ) == (ConfigProblem.CLEARTEXT_ADDRESS, "model.base_url", Source.FILE, host)


@pytest.mark.parametrize(
    ("base_url", "loopback"),
    [
        ("https://models.example/v1", False),
        ("https://models.example:8443", False),
        ("https://localhost:8443/v1", True),
        ("https://[::1]/v1", True),
        ("HTTPS://models.example/v1", False),
    ],
)
def test_encrypted_address_needs_no_listed_host(
    home: Path, base_url: str, loopback: bool
) -> None:
    """Whether the host is this machine still matters: a request to it must skip proxies."""
    write(home, **{**LOCAL, "base_url": base_url})

    address = model(home).address

    assert address is not None
    assert (address.url, address.encrypted, address.loopback) == (
        base_url,
        True,
        loopback,
    )


@pytest.mark.parametrize(
    "base_url",
    [
        "http://user:password@localhost:11434/v1",
        "http://localhost@evil.example/v1",
        "http://localhost:11434@evil.example/v1",
        "http://localhost\\@evil.example/v1",
        "http://evil.example\\.localhost/v1",
        "http://localhost/v1?api_key=abc",
        "http://localhost/v1?",
        "http://localhost/v1#@evil.example",
        "http://localhost#",
        "ftp://localhost/v1",
        "file:///etc/passwd",
        "unix:///var/run/model.sock",
        "//localhost/v1",
        "localhost:11434/v1",
        "localhost",
        "http:///v1",
        "http://:11434/v1",
        "http://local host/v1",
        " http://localhost/v1",
        "http://localhost/v1\n",
        "http://loc\talhost/v1",
        "http://localhost:port/v1",
        "http://localhost:99999/v1",
        "http://localhost:0/v1",
        "http://localhost/v1\\..\\admin",
        "http://[::1]x/v1",
        "http://[12345::1]/v1",
        "http://[::1/v1",
        "http://[::1%25eth0]/v1",
        "http://[localhost]/v1",
        "http://[127.0.0.1]/v1",
        "http://[abc]/v1",
        "http://[::1]:/v1",
        "http://\uff4cocalhost/v1",
        "http://-ollama/v1",
        "",
    ],
)
def test_address_that_is_not_scheme_host_port_and_path_is_refused_when_read(
    home: Path, base_url: str
) -> None:
    """Two programs can read such an address as two hosts; a credential in it is a key."""
    write(home, **{**LOCAL, "base_url": base_url, "http_hosts": ["evil.example"]})

    with pytest.raises(ConfigurationError) as caught:
        load(environment={}, home=home)

    assert (caught.value.problem, caught.value.key, caught.value.source) == (
        ConfigProblem.WRONG_VALUE,
        "model.base_url",
        Source.FILE,
    )


@pytest.mark.parametrize(("value", "text"), [(0.2, "0.2"), (0, "0")])
def test_temperature_for_a_provider_that_takes_none_is_refused(
    home: Path, value: float, text: str
) -> None:
    """Ignored, it would let the user believe the replies are sampled at that value."""
    write(home, **{**ANTHROPIC, "temperature": value})
    with pytest.raises(ConfigurationError) as from_file:
        model(home)

    write(home, **ANTHROPIC)
    with pytest.raises(ConfigurationError) as from_environment:
        model(home, {"FACTAI_MODEL_TEMPERATURE": text})

    assert [
        (error.problem, error.key, error.source)
        for error in (from_file.value, from_environment.value)
    ] == [
        (ConfigProblem.NOT_FOR_PROVIDER, "model.temperature", Source.FILE),
        (ConfigProblem.NOT_FOR_PROVIDER, "model.temperature", Source.ENVIRONMENT),
    ]


def test_provider_that_takes_a_temperature_gets_zero_unless_one_is_written(
    home: Path,
) -> None:
    write(home, **LOCAL)
    by_default = model(home).temperature
    write(home, **{**LOCAL, "temperature": 0.7})

    assert (by_default, model(home).temperature) == (0.0, 0.7)


def test_provider_whose_service_has_its_own_temperature_gets_one_only_if_written(
    home: Path,
) -> None:
    """For Gemini 3 Google advises its default, and warns that a lower one can loop."""
    write(home, **GEMINI)
    by_default = model(home)
    write(home, **{**GEMINI, "temperature": 0.2})
    written = model(home).temperature
    write(home, **{**GEMINI, "temperature": -0.0})
    zero = model(home).temperature

    assert (by_default.provider, by_default.temperature, by_default.timeout_s) == (
        Provider.GEMINI,
        None,
        600,
    )
    assert written == 0.2
    assert zero is not None
    assert (zero, math.copysign(1.0, zero)) == (0.0, 1.0)


def test_temperature_written_as_negative_zero_is_zero(home: Path) -> None:
    """The temperature enters the identity of a reading: zero must have one spelling."""
    write(home, **{**LOCAL, "temperature": -0.0})

    temperature = model(home).temperature

    assert (temperature, math.copysign(1.0, temperature)) == (0.0, 1.0)
