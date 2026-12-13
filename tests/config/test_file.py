"""Tests of the configuration file: what it may hold, and what is refused as written."""

import traceback
from pathlib import Path

import pytest

from factai.config import (
    ConfigProblem,
    Configuration,
    ConfigurationError,
    ModelSettings,
    Provider,
    ServiceAddress,
    Source,
    load,
)

DOCUMENTED_EXAMPLE = """\
version: 1
model:
  provider: local                  # anthropic | openai | gemini | local
  name: qwen2.5-coder:7b
  context_tokens: 32768            # required by the commands that use a model
  max_output_tokens: 6000          # optional
  temperature: 0                   # optional
  key_env: OPENAI_API_KEY          # optional: the variable the key is read from
  base_url: http://localhost:11434/v1   # only for local
  http_hosts: [ollama]             # optional, only for local
  timeout_s: 1800                  # required with base_url; otherwise 600
"""


def in_model(line: str) -> str:
    return f"version: 1\nmodel:\n  {line}\n"


def write(home: Path, content: str | bytes) -> Path:
    file = home / ".config" / "factai" / "config.yml"
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_bytes(content.encode() if isinstance(content, str) else content)
    return file


def load_for(home: Path) -> Configuration:
    return load(environment={}, home=home)


def test_documented_example_configures_a_model_on_this_machine(home: Path) -> None:
    write(home, DOCUMENTED_EXAMPLE)

    assert load_for(home).model() == ModelSettings(
        provider=Provider.LOCAL,
        name="qwen2.5-coder:7b",
        context_tokens=32768,
        max_output_tokens=6000,
        temperature=0.0,
        key_env="OPENAI_API_KEY",
        address=ServiceAddress(
            url="http://localhost:11434/v1",
            host="localhost",
            encrypted=False,
            loopback=True,
        ),
        timeout_s=1800,
    )


@pytest.mark.parametrize(
    ("content", "key"),
    [
        ("version: 1\nmodels:\n  name: m\n", "models"),
        ("version: 1\nlanguage: it\n", "language"),
        (in_model("contxt_tokens: 32768"), "model.contxt_tokens"),
        (in_model("api_key: abc"), "model.api_key"),
        (in_model("verify_tls: false"), "model.verify_tls"),
        ("version: 1\n1: x\n", None),
        ("version: 1\n~: x\n", None),
        ("version: 1\nyes: x\n", None),
        (in_model("7: x"), None),
        ('version: 1\n"a\\e[2J": x\n', None),
        ("version: 1\n" + "k" * 65 + ": x\n", None),
    ],
)
def test_key_that_factai_does_not_know_is_refused(
    home: Path, content: str, key: str | None
) -> None:
    """A mistyped key that is ignored leaves a default in force without anyone noticing.

    The error names the key only when it is a short plain word, fit for a terminal.
    """
    write(home, content)

    with pytest.raises(ConfigurationError) as caught:
        load_for(home)

    assert (caught.value.problem, caught.value.key, caught.value.source) == (
        ConfigProblem.UNKNOWN_KEY,
        key,
        Source.FILE,
    )


@pytest.mark.parametrize(
    ("line", "key"),
    [
        ("context_tokens: true", "model.context_tokens"),
        ("context_tokens: '32768'", "model.context_tokens"),
        ("context_tokens: 32768.0", "model.context_tokens"),
        ("context_tokens: 0", "model.context_tokens"),
        ("context_tokens: -32768", "model.context_tokens"),
        ("context_tokens: 2147483648", "model.context_tokens"),
        ("max_output_tokens: yes", "model.max_output_tokens"),
        ("max_output_tokens: 0", "model.max_output_tokens"),
        ("timeout_s: 600.5", "model.timeout_s"),
        ("timeout_s: '600'", "model.timeout_s"),
        ("timeout_s: 0", "model.timeout_s"),
        ("temperature: true", "model.temperature"),
        ("temperature: '0'", "model.temperature"),
        ("temperature: -0.1", "model.temperature"),
        ("temperature: .inf", "model.temperature"),
        ("temperature: .nan", "model.temperature"),
        ("provider: azure", "model.provider"),
        ("provider: scripted", "model.provider"),
        ("provider: Local", "model.provider"),
        ("name: ''", "model.name"),
        ("name: 4", "model.name"),
        ("name: 'gpt-4o '", "model.name"),
        ('name: "gpt\\n4o"', "model.name"),
        ('name: "gpt-4o\\n"', "model.name"),
        ('name: "gpt\\e[2J"', "model.name"),
        ("name: " + "m" * 201, "model.name"),
        ("key_env: sk-ant-api03-not-a-name", "model.key_env"),
        ("key_env: 1KEY", "model.key_env"),
        ('key_env: "OPENAI_API_KEY\\n"', "model.key_env"),
        ("key_env: 'MY KEY'", "model.key_env"),
        ("key_env: [OPENAI_API_KEY]", "model.key_env"),
        ("base_url: [http://localhost/v1]", "model.base_url"),
        ("base_url: 11434", "model.base_url"),
        ("http_hosts: ollama", "model.http_hosts"),
        ("http_hosts: [1]", "model.http_hosts"),
        ("http_hosts: ['ollama/v1']", "model.http_hosts"),
        ("http_hosts: ['http://ollama']", "model.http_hosts"),
        ("http_hosts: ['']", "model.http_hosts"),
    ],
)
def test_value_of_the_wrong_kind_is_refused_and_never_converted(
    home: Path, line: str, key: str
) -> None:
    """A value read as another one, like `true` as 1 token, would be used without notice."""
    write(home, in_model(line))

    with pytest.raises(ConfigurationError) as caught:
        load_for(home)

    assert (caught.value.problem, caught.value.key, caught.value.source) == (
        ConfigProblem.WRONG_VALUE,
        key,
        Source.FILE,
    )


@pytest.mark.parametrize(
    ("content", "problem", "key"),
    [
        ("model:\n  name: m\n", ConfigProblem.MISSING_KEY, "version"),
        ("", ConfigProblem.MISSING_KEY, "version"),
        ("# only a comment\n", ConfigProblem.MISSING_KEY, "version"),
        ("version: 2\n", ConfigProblem.UNSUPPORTED_VERSION, "version"),
        ("version: 0\n", ConfigProblem.UNSUPPORTED_VERSION, "version"),
        ("version: '1'\n", ConfigProblem.WRONG_VALUE, "version"),
        ("version: 1.0\n", ConfigProblem.WRONG_VALUE, "version"),
        ("version: true\n", ConfigProblem.WRONG_VALUE, "version"),
        ("version: 1\nmodel: [name]\n", ConfigProblem.WRONG_VALUE, "model"),
        ("version: 1\nmodel: local\n", ConfigProblem.WRONG_VALUE, "model"),
    ],
)
def test_file_must_say_it_is_written_for_version_one(
    home: Path, content: str, problem: ConfigProblem, key: str
) -> None:
    """A file written for a later format may give the same keys another meaning."""
    write(home, content)

    with pytest.raises(ConfigurationError) as caught:
        load_for(home)

    assert (caught.value.problem, caught.value.key, caught.value.source) == (
        problem,
        key,
        Source.FILE,
    )


@pytest.mark.parametrize(
    ("content", "key"),
    [
        ("version: 1\nversion: 1\n", "version"),
        ("version: 1\nmodel: {}\nmodel:\n  name: m\n", "model"),
        (in_model("name: first\n  name: second"), "model.name"),
        (in_model('name: first\n  "name": first'), "model.name"),
        (
            in_model("timeout_s: 600\n  context_tokens: 1\n  timeout_s: 60"),
            "model.timeout_s",
        ),
    ],
)
def test_key_written_twice_is_refused(home: Path, content: str, key: str) -> None:
    """The YAML reader keeps the last one in silence: which one the user meant is unknown."""
    write(home, content)

    with pytest.raises(ConfigurationError) as caught:
        load_for(home)

    assert (caught.value.problem, caught.value.key, caught.value.source) == (
        ConfigProblem.DUPLICATE_KEY,
        key,
        Source.FILE,
    )


@pytest.mark.parametrize(
    "content",
    [
        b"version: 1\nmodel:\n  name: caf\xe9\n",
        b"version: 1\nmodel: [\n",
        b"version: 1\n\tmodel: {}\n",
        b"- version: 1\n",
        b"version 1\n",
        b"version: 1\n---\nversion: 1\n",
        b"version: 1\n? [a, b]\n: x\n",
        "version: 1\n".encode("utf-16"),
        b"version: 1\nmodel:\n  name: 2026-13-45\n",
        b"version: 1\nmodel:\n  context_tokens: " + b"9" * 5000 + b"\n",
        b"version: 1\nmodel:\n  http_hosts: " + b"[" * 5000 + b"\n",
    ],
)
def test_file_that_is_not_one_yaml_mapping_in_utf8_is_refused(
    home: Path, content: bytes
) -> None:
    write(home, content)

    with pytest.raises(ConfigurationError) as caught:
        load_for(home)

    assert (caught.value.problem, caught.value.key, caught.value.source) == (
        ConfigProblem.UNREADABLE_FILE,
        None,
        Source.FILE,
    )


def test_folder_in_place_of_the_file_is_refused(home: Path) -> None:
    (home / ".config" / "factai" / "config.yml").mkdir(parents=True)

    with pytest.raises(ConfigurationError) as caught:
        load_for(home)

    assert caught.value.problem is ConfigProblem.UNREADABLE_FILE


@pytest.mark.parametrize(
    "value",
    [
        '!!python/object/apply:os.system ["touch {marker}"]',
        '!!python/object/apply:subprocess.check_call [["touch", "{marker}"]]',
        '!!python/object/new:os.system ["touch {marker}"]',
    ],
)
def test_yaml_that_asks_to_run_code_is_refused_and_runs_nothing(
    home: Path, tmp_path: Path, value: str
) -> None:
    marker = tmp_path / "marker"
    write(home, in_model("name: " + value.format(marker=marker)))

    with pytest.raises(ConfigurationError) as caught:
        load_for(home)

    assert caught.value.problem is ConfigProblem.UNREADABLE_FILE
    assert not marker.exists()


def test_file_whose_parts_repeat_each_other_is_read_once(home: Path) -> None:
    """A YAML alias gives a part again: followed each time, 40 levels never end."""
    levels = "".join(
        f"k{level}: &k{level} {{a: *k{level - 1}, b: *k{level - 1}}}\n"
        for level in range(1, 40)
    )
    write(home, "k0: &k0 {a: 1}\n" + levels + "version: 1\n")

    with pytest.raises(ConfigurationError) as caught:
        load_for(home)

    assert (caught.value.problem, caught.value.key) == (ConfigProblem.UNKNOWN_KEY, "k0")


def test_key_written_without_a_value_counts_as_not_written(home: Path) -> None:
    write(
        home,
        "version: 1\nmodel:\n  provider: openai\n  name: gpt-4o\n"
        "  context_tokens: 128000\n  temperature:\n  timeout_s:\n  key_env: ~\n",
    )

    settings = load_for(home).model()

    assert (settings.temperature, settings.timeout_s, settings.key_env) == (
        0.0,
        600,
        None,
    )


@pytest.mark.parametrize(
    "content",
    [
        in_model("key_env: sk-ant-api03-PLANTED-SECRET"),
        in_model("name: [sk-ant-api03-PLANTED-SECRET"),
        in_model(
            "base_url: https://user:sk-ant-api03-PLANTED-SECRET@models.example/v1"
        ),
        "version: sk-ant-api03-PLANTED-SECRET\n",
    ],
)
def test_error_never_carries_what_the_file_holds_as_a_value(
    home: Path, content: str
) -> None:
    """Whoever writes a key where its variable name goes must not find it in a log."""
    write(home, content)

    with pytest.raises(ConfigurationError) as caught:
        load_for(home)

    shown = "".join(traceback.format_exception(caught.value)) + repr(caught.value)
    assert "PLANTED-SECRET" not in shown
