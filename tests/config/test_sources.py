"""Tests of where a key comes from: the command line, the environment, the user's file."""

import traceback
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
    config_file,
    load,
)
from factai.config import environment as environment_module
from factai.config.schema import ModelKeys

OPENAI = {"provider": "openai", "name": "gpt-4o", "context_tokens": 128000}


def write(folder: Path, **model: object) -> None:
    """Write a configuration file in the `factai` folder under ``folder``."""
    file = folder / "factai" / "config.yml"
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(yaml.safe_dump({"version": 1, "model": model}))


def model(
    home: Path,
    variables: Mapping[str, str] | None = None,
    model_option: str | None = None,
) -> ModelSettings:
    return load(
        environment=variables or {}, home=home, model_option=model_option
    ).model()


@pytest.mark.parametrize(
    ("variables", "expected"),
    [
        ({"XDG_CONFIG_HOME": "/etc/xdg-anna"}, "/etc/xdg-anna/factai/config.yml"),
        ({}, "/home/anna/.config/factai/config.yml"),
        ({"XDG_CONFIG_HOME": ""}, "/home/anna/.config/factai/config.yml"),
        ({"XDG_CONFIG_HOME": "cfg"}, "/home/anna/.config/factai/config.yml"),
        ({"XDG_CONFIG_HOME": "./cfg"}, "/home/anna/.config/factai/config.yml"),
        ({"XDG_DATA_HOME": "/data"}, "/home/anna/.config/factai/config.yml"),
    ],
)
def test_file_is_in_the_configuration_folder_of_the_user(
    variables: dict[str, str], expected: str
) -> None:
    assert config_file(variables, Path("/home/anna")) == Path(expected)


def test_files_of_the_repository_the_command_runs_in_are_never_read(
    tmp_path: Path, home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Whoever writes in the analysed repository must not choose where its text is sent."""
    repository = tmp_path / "repository"
    write(repository / "cfg", provider="local", name="planted", context_tokens=1)
    planted = (repository / "cfg" / "factai" / "config.yml").read_bytes()
    (repository / ".factai").mkdir()
    (repository / ".factai" / "config.yml").write_bytes(planted)
    write(home / ".config", **OPENAI)
    monkeypatch.chdir(repository)

    settings = model(home, {"XDG_CONFIG_HOME": "cfg"})

    assert (settings.provider, settings.name) == (Provider.OPENAI, "gpt-4o")


def test_without_a_file_the_environment_alone_configures_the_model(home: Path) -> None:
    variables = {
        "FACTAI_MODEL_PROVIDER": "local",
        "FACTAI_MODEL_NAME": "qwen2.5-coder:7b",
        "FACTAI_MODEL_CONTEXT_TOKENS": "8192",
        "FACTAI_MODEL_MAX_OUTPUT_TOKENS": "1000",
        "FACTAI_MODEL_TEMPERATURE": "0.20",
        "FACTAI_MODEL_KEY_ENV": "GPU1_KEY",
        "FACTAI_MODEL_BASE_URL": "http://gpu1:8000/v1",
        "FACTAI_MODEL_HTTP_HOSTS": "ollama,gpu1",
        "FACTAI_MODEL_TIMEOUT_S": "900",
    }

    assert model(home, variables) == ModelSettings(
        provider=Provider.LOCAL,
        name="qwen2.5-coder:7b",
        context_tokens=8192,
        max_output_tokens=1000,
        temperature=0.2,
        key_env="GPU1_KEY",
        address=ServiceAddress(
            url="http://gpu1:8000/v1", host="gpu1", encrypted=False, loopback=False
        ),
        timeout_s=900,
    )


def test_every_key_of_the_file_has_its_variable() -> None:
    """A key added to the file and forgotten here could not be set for one command."""
    assert set(environment_module.FROM_TEXT) == set(ModelKeys.model_fields)


def test_variable_replaces_the_key_of_the_file_and_no_other(home: Path) -> None:
    write(home / ".config", **OPENAI, max_output_tokens=4000)

    settings = model(home, {"FACTAI_MODEL_CONTEXT_TOKENS": "64000"})

    assert (settings.name, settings.context_tokens, settings.max_output_tokens) == (
        "gpt-4o",
        64000,
        4000,
    )


def test_option_replaces_provider_and_name_of_file_and_environment(home: Path) -> None:
    write(home / ".config", **OPENAI, max_output_tokens=4000)
    variables = {"FACTAI_MODEL_NAME": "gpt-4o-mini", "FACTAI_MODEL_TIMEOUT_S": "90"}

    settings = model(home, variables, "anthropic:claude-sonnet")

    assert settings == ModelSettings(
        provider=Provider.ANTHROPIC,
        name="claude-sonnet",
        context_tokens=128000,
        max_output_tokens=4000,
        temperature=None,
        key_env=None,
        address=None,
        timeout_s=90,
    )


def test_name_given_with_the_option_may_contain_colons(home: Path) -> None:
    """Local services name a model with its variant after a colon."""
    variables = {
        "FACTAI_MODEL_CONTEXT_TOKENS": "8192",
        "FACTAI_MODEL_BASE_URL": "http://localhost:11434/v1",
        "FACTAI_MODEL_TIMEOUT_S": "600",
    }

    settings = model(home, variables, "local:hf.co/org/model:Q4_K_M")

    assert (settings.provider, settings.name) == (
        Provider.LOCAL,
        "hf.co/org/model:Q4_K_M",
    )


@pytest.mark.parametrize(
    ("model_option", "key"),
    [
        ("gpt-4o", "model.provider"),
        ("azure:gpt-4o", "model.provider"),
        ("Anthropic:claude-sonnet", "model.provider"),
        (":claude-sonnet", "model.provider"),
        ("", "model.provider"),
        ("anthropic", "model.name"),
        ("anthropic:", "model.name"),
        ("anthropic: claude-sonnet", "model.name"),
    ],
)
def test_option_that_is_not_a_provider_and_a_name_is_refused(
    home: Path, model_option: str, key: str
) -> None:
    with pytest.raises(ConfigurationError) as caught:
        load(environment={}, home=home, model_option=model_option)

    assert (caught.value.problem, caught.value.key, caught.value.source) == (
        ConfigProblem.WRONG_VALUE,
        key,
        Source.COMMAND_LINE,
    )


@pytest.mark.parametrize(
    ("variable", "text"),
    [
        ("CONTEXT_TOKENS", "8_192"),
        ("CONTEXT_TOKENS", "8192.0"),
        ("CONTEXT_TOKENS", " 8192"),
        ("CONTEXT_TOKENS", "8192\n"),
        ("CONTEXT_TOKENS", "+8192"),
        ("CONTEXT_TOKENS", "0x2000"),
        ("CONTEXT_TOKENS", "٨١٩٢"),
        ("CONTEXT_TOKENS", "true"),
        ("CONTEXT_TOKENS", "0"),
        ("CONTEXT_TOKENS", "9" * 5000),
        ("TIMEOUT_S", "10m"),
        ("MAX_OUTPUT_TOKENS", "-1"),
        ("TEMPERATURE", "0_1.5"),
        ("TEMPERATURE", "1e-1"),
        ("TEMPERATURE", ".5"),
        ("TEMPERATURE", "5."),
        ("TEMPERATURE", "+0.5"),
        ("TEMPERATURE", "-0.5"),
        ("TEMPERATURE", "0,5"),
        ("TEMPERATURE", "nan"),
        ("TEMPERATURE", "inf"),
        ("PROVIDER", "azure"),
        ("NAME", " "),
        ("KEY_ENV", "sk-ant-api03-not-a-name"),
        ("BASE_URL", "localhost:11434"),
        ("HTTP_HOSTS", "ollama, gpu1"),
        ("HTTP_HOSTS", "ollama,,gpu1"),
        ("HTTP_HOSTS", '["ollama"]'),
    ],
)
def test_variable_whose_text_is_not_a_value_of_its_key_is_refused(
    home: Path, variable: str, text: str
) -> None:
    """A text read loosely, like `0_1.5` as 1.5, would set what the user did not write."""
    with pytest.raises(ConfigurationError) as caught:
        load(environment={f"FACTAI_MODEL_{variable}": text}, home=home)

    assert (caught.value.problem, caught.value.key, caught.value.source) == (
        ConfigProblem.WRONG_VALUE,
        f"model.{variable.lower()}",
        Source.ENVIRONMENT,
    )


@pytest.mark.parametrize(
    "variable",
    [
        "FACTAI_MODEL_CONTXT_TOKENS",
        "FACTAI_MODEL_context_tokens",
        "FACTAI_MODEL_VERSION",
        "FACTAI_MODEL_",
        "FACTAI_MODEL_MODEL_NAME",
    ],
)
def test_variable_that_names_no_key_is_refused(home: Path, variable: str) -> None:
    """A mistyped variable that is ignored leaves the file in force without notice."""
    write(home / ".config", **OPENAI)

    with pytest.raises(ConfigurationError) as caught:
        load(environment={variable: "1"}, home=home)

    assert (caught.value.problem, caught.value.key, caught.value.source) == (
        ConfigProblem.UNKNOWN_KEY,
        variable,
        Source.ENVIRONMENT,
    )


def test_variable_with_a_name_that_cannot_be_shown_is_refused_without_it(
    home: Path,
) -> None:
    with pytest.raises(ConfigurationError) as caught:
        load(environment={"FACTAI_MODEL_\x1b[2J": "1"}, home=home)

    assert (caught.value.problem, caught.value.key) == (ConfigProblem.UNKNOWN_KEY, None)


def test_variables_of_other_programs_and_empty_ones_change_nothing(home: Path) -> None:
    write(home / ".config", **OPENAI)
    variables = {
        "FACTAI_MODELS_NAME": "other",
        "FACTAI_VERSION": "2",
        "XFACTAI_MODEL_NAME": "other",
        "factai_model_name": "other",
        "FACTAI_MODEL_NAME": "",
        "FACTAI_MODEL_CONTXT_TOKENS": "",
    }

    settings = model(home, variables)

    assert (settings.name, settings.context_tokens) == ("gpt-4o", 128000)


def test_wrong_value_in_the_file_is_refused_even_when_a_variable_replaces_it(
    home: Path,
) -> None:
    """The file is wrong for every later command that runs without the variable."""
    write(home / ".config", **{**OPENAI, "context_tokens": "128000"})

    with pytest.raises(ConfigurationError) as caught:
        load(environment={"FACTAI_MODEL_CONTEXT_TOKENS": "64000"}, home=home)

    assert (caught.value.key, caught.value.source) == (
        "model.context_tokens",
        Source.FILE,
    )


@pytest.mark.parametrize(
    ("variables", "model_option"),
    [
        ({"FACTAI_MODEL_KEY_ENV": "sk-ant-api03-PLANTED-SECRET"}, None),
        ({"FACTAI_MODEL_BASE_URL": "https://u:PLANTED-SECRET@models.example"}, None),
        ({}, "anthropic:\x1b]8;;PLANTED-SECRET"),
    ],
)
def test_error_never_carries_the_text_of_a_variable_or_of_the_option(
    home: Path, variables: dict[str, str], model_option: str | None
) -> None:
    with pytest.raises(ConfigurationError) as caught:
        load(environment=variables, home=home, model_option=model_option)

    shown = "".join(traceback.format_exception(caught.value)) + repr(caught.value)
    assert "PLANTED-SECRET" not in shown
