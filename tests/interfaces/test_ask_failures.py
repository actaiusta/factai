"""What `factai ask` says when it cannot ask, or when the provider gives no reply."""

import re
import sys
from pathlib import Path
from typing import Any

import pytest

from factai.providers import (
    CompletionResponse,
    ErrorKind,
    FinishReason,
    ProviderError,
)

FILES = {"src/app.py": "def run():\n    return 1\n"}
MARKER = "QUESTION-MARKER-5e0d"


def ask(factai: Any, *arguments: str, **options: Any) -> Any:
    environment = {**factai.model_environment, **options.pop("environment", {})}
    return factai(
        "ask",
        f"{MARKER}?",
        "--from",
        "app.py",
        *arguments,
        environment=environment,
        **options,
    )


def lines(ran: Any) -> list[str]:
    return ran.err.splitlines()


def test_missing_key_is_said_before_the_repository_is_indexed(
    checkout: Any, factai: Any
) -> None:
    checkout.write("src/app.py", "def run():\n    return 1\n")
    checkout.commit()

    ran = ask(
        factai,
        environment={
            "FACTAI_MODEL_PROVIDER": "anthropic",
            "FACTAI_MODEL_NAME": "claude-test",
            "FACTAI_MODEL_BASE_URL": "",
            "FACTAI_MODEL_TIMEOUT_S": "",
        },
    )

    assert (ran.code, ran.out) == (1, "")
    assert lines(ran) == [
        "factai: ANTHROPIC_API_KEY, the key of anthropic, is not set.",
        "Set it, or see what would be read with --plan.",
    ]
    # No archive was made: nothing of the repository was read.
    assert not (checkout.data / "factai").exists()


def test_library_of_the_provider_not_installed(
    indexing: Any, factai: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    indexing(FILES)
    monkeypatch.delitem(sys.modules, "factai.providers.adapters.gemini", raising=False)
    monkeypatch.setitem(sys.modules, "google.genai", None)
    if "google" in sys.modules:
        monkeypatch.delattr(sys.modules["google"], "genai", raising=False)

    ran = ask(
        factai,
        environment={
            "FACTAI_MODEL_PROVIDER": "gemini",
            "FACTAI_MODEL_BASE_URL": "",
            "FACTAI_MODEL_TIMEOUT_S": "",
            "GEMINI_API_KEY": "AIza-test",
        },
    )

    assert (ran.code, lines(ran)) == (
        1,
        [
            "factai: the library of the provider gemini is not installed.",
            "Install factai[gemini].",
        ],
    )


@pytest.mark.parametrize(
    ("environment", "file", "said"),
    [
        (
            {"FACTAI_MODEL_COLOUR": "red"},
            None,
            [
                "factai: FACTAI_MODEL_COLOUR names no key of the configuration.",
                "Remove it, or correct its name.",
            ],
        ),
        (
            {},
            "version: 1\nmodel:\n  colour: red\n",
            [
                "factai: model.colour, in the configuration file, is not a key of the configuration.",
                "Remove it, or correct its name.",
            ],
        ),
        (
            {"FACTAI_MODEL_CONTEXT_TOKENS": "8192.0"},
            None,
            [
                "factai: model.context_tokens, in FACTAI_MODEL_CONTEXT_TOKENS, holds a value it does not admit.",
                "Write a value of its type, within its limits.",
            ],
        ),
        (
            {"FACTAI_MODEL_TIMEOUT_S": ""},
            None,
            [
                "factai: model.timeout_s is not set.",
                (
                    "Write it in {file}, or set FACTAI_MODEL_TIMEOUT_S."
                    " 600 seconds suit a graphics card, 1800 or more a processor."
                ),
            ],
        ),
        (
            {},
            "version: 1\nmodel:\n  name: a\n  name: b\n",
            [
                "factai: model.name is written twice in the configuration file.",
                "Keep one.",
            ],
        ),
        (
            {},
            "version: 1\nmodel: [\n",
            [
                "factai: the configuration file is not one YAML document of UTF-8 text.",
                "Correct {file}.",
            ],
        ),
        (
            {},
            "version: 2\n",
            [
                "factai: the configuration file is of a version this factai does not read.",
                "Write version: 1.",
            ],
        ),
        (
            {"FACTAI_MODEL_PROVIDER": "openai", "OPENAI_API_KEY": "sk-test"},
            None,
            [
                "factai: model.base_url, in FACTAI_MODEL_BASE_URL, does not apply to the chosen provider.",
                "Remove it.",
            ],
        ),
        (
            {"FACTAI_MODEL_BASE_URL": "http://gpu1:8080/v1"},
            None,
            [
                "factai: model.base_url, in FACTAI_MODEL_BASE_URL, would send text unencrypted to gpu1.",
                "Use https, or list the host in model.http_hosts.",
            ],
        ),
    ],
)
def test_configuration_that_cannot_be_used_names_the_key_and_where(
    indexing: Any,
    factai: Any,
    checkout: Any,
    environment: dict[str, str],
    file: str | None,
    said: list[str],
) -> None:
    indexing(FILES)
    written = Path(checkout.home) / ".config" / "factai" / "config.yml"
    if file is not None:
        written.parent.mkdir(parents=True)
        written.write_text(file, encoding="utf-8")

    ran = ask(factai, environment=environment)

    assert (ran.code, ran.out) == (1, "")
    assert lines(ran) == [line.replace("{file}", str(written)) for line in said]


def test_model_option_that_names_no_provider(indexing: Any, factai: Any) -> None:
    indexing(FILES)

    ran = ask(factai, "--model", "nobody:model")

    assert lines(ran) == [
        "factai: model.provider, in --model, holds a value it does not admit.",
        "Write a value of its type, within its limits.",
    ]


def test_context_that_does_not_hold_the_instructions_and_the_reply(
    indexing: Any, factai: Any
) -> None:
    indexing(FILES)

    ran = ask(factai, environment={"FACTAI_MODEL_CONTEXT_TOKENS": "4096"})

    assert ran.code == 1
    first, second = lines(ran)
    assert first.startswith(
        "factai: model.context_tokens, 4,096, does not hold the instructions, "
    )
    assert first.endswith(" tokens, and the reply, 6,000.")
    assert second == "Raise model.context_tokens, or lower model.max_output_tokens."


@pytest.mark.parametrize(
    ("question", "said"),
    [
        (" \n\t", "factai: the question is empty."),
        ("x" * 4001, "factai: the question is longer than 4,000 characters."),
    ],
)
def test_question_outside_its_limits(
    indexing: Any, factai: Any, question: str, said: str
) -> None:
    indexing(FILES)

    ran = factai(
        "ask", question, "--from", "app.py", environment=factai.model_environment
    )

    assert (ran.code, lines(ran)) == (
        1,
        [said, "Write the question as the first argument of ask."],
    )


def test_more_than_twenty_starting_points(indexing: Any, factai: Any) -> None:
    indexing({f"src/m{n:02}.py": f"def f{n}():\n    return {n}\n" for n in range(21)})
    starts = [part for n in range(21) for part in ("--from", f"m{n:02}.py")]

    ran = factai("ask", "Which?", *starts, environment=factai.model_environment)

    assert (ran.code, lines(ran)) == (
        1,
        ["factai: more than 20 starting points.", "Name at most 20 with --from."],
    )


def test_starting_point_that_names_no_unit(indexing: Any, factai: Any) -> None:
    indexing(FILES)

    ran = factai(
        "ask", "Which?", "--from", "nothing.py", environment=factai.model_environment
    )

    assert ran.code == 1
    assert lines(ran)[0] == "factai: no unit of the state has a key that ends so."


def test_starting_point_that_names_a_folder(indexing: Any, factai: Any) -> None:
    indexing({**FILES, "docs/a.md": "# A\n"})

    ran = factai(
        "ask", "Which?", "--from", "docs", environment=factai.model_environment
    )

    assert (ran.code, lines(ran)) == (
        1,
        ["factai: a folder is not a unit to show or read.", "List it with factai map."],
    )


@pytest.mark.parametrize(
    ("refused", "said"),
    [
        (
            ProviderError(ErrorKind.AUTH, status=401),
            [
                "factai: the service of the model refused the request as not authorised.",
                "Name the variable that holds its key in model.key_env.",
            ],
        ),
        (
            ProviderError(ErrorKind.INVALID_REQUEST, status=404),
            [
                "factai: the provider refused the request (status 404).",
                "Check model.name and the other keys of the model.",
            ],
        ),
        (
            ProviderError(ErrorKind.INVALID_REQUEST),
            [
                "factai: the provider refused the request.",
                "Check model.name and the other keys of the model.",
            ],
        ),
    ],
)
def test_request_refused_ends_with_code_1_and_no_observation(
    indexing: Any, factai: Any, refused: ProviderError, said: list[str]
) -> None:
    indexing(FILES)

    ran = ask(factai, replies=[refused])
    later = ask(factai, replies=[factai.answer()])

    assert (ran.code, ran.out, lines(ran)) == (1, "", said)
    assert "reused" not in later.out.splitlines()[0]


def test_key_refused_names_its_variable(indexing: Any, factai: Any) -> None:
    indexing(FILES)

    ran = ask(
        factai,
        environment={"FACTAI_MODEL_KEY_ENV": "TEAM_KEY", "TEAM_KEY": "k"},
        replies=[ProviderError(ErrorKind.AUTH, status=401)],
    )

    assert lines(ran) == [
        "factai: the provider refused the key in TEAM_KEY.",
        "Check that it is a valid key of local.",
    ]


@pytest.mark.parametrize(
    ("kind", "said"),
    [
        (
            ErrorKind.RATE_LIMIT,
            [
                "factai: the provider still refused for too many requests after the new attempts.",
                "Ask again later; the observation is recorded as interrupted.",
            ],
        ),
        (
            ErrorKind.TRANSIENT,
            [
                "factai: the provider gave no reply after the new attempts.",
                "Ask again later; the observation is recorded as interrupted.",
            ],
        ),
        (
            ErrorKind.TIMEOUT,
            [
                "factai: the model did not answer within model.timeout_s, 600 seconds.",
                "Raise model.timeout_s; the observation is recorded as interrupted.",
            ],
        ),
        (
            ErrorKind.CONTEXT_OVERFLOW,
            [
                "factai: the provider refused the prompt as longer than the context of the model.",
                "Set model.context_tokens to the context the service gives the model.",
            ],
        ),
        (
            ErrorKind.RESPONSE_TOO_LARGE,
            [
                "factai: the reply of the provider is larger than 256 KiB, and was not read.",
                "Lower model.max_output_tokens, or check the service.",
            ],
        ),
    ],
)
def test_provider_without_a_reply_interrupts_the_observation_with_code_2(
    indexing: Any, factai: Any, kind: ErrorKind, said: list[str]
) -> None:
    indexing(FILES)

    ran = ask(factai, replies=[ProviderError(kind, status=503)])

    assert ran.code == 2
    assert lines(ran) == said
    shown = ran.out.splitlines()
    assert shown[-2].startswith(
        "Coverage   0 of 1 starting point read · 0 units read in full"
    )
    assert shown[-1] == f"Status     interrupted (provider_error: {kind.value})"


def test_why_of_an_interrupted_observation_says_the_error_of_the_provider(
    indexing: Any, factai: Any
) -> None:
    indexing(FILES)
    asked = ask(factai, replies=[ProviderError(ErrorKind.RATE_LIMIT, status=429)])
    (name,) = re.findall(r"O-[0-9a-f]{4,}", asked.out.splitlines()[0])

    ran = factai("why", name)

    assert ran.code == 0
    assert (
        ran.out.splitlines()[-1]
        == "Status     interrupted (provider_error: rate_limit)"
    )


def test_prompt_cut_by_the_service_says_both_counts(indexing: Any, factai: Any) -> None:
    indexing(FILES)
    reply = CompletionResponse(
        factai.answer(), FinishReason.STOP, "stop", input_tokens=7, output_tokens=3
    )

    ran = ask(factai, replies=[reply])

    assert ran.code == 2
    first, second = lines(ran)
    assert first.startswith("factai: the service counted 7 tokens of the about ")
    assert first.endswith(" sent: it cut the prompt.")
    assert second == "Make the context of the service match model.context_tokens."
    assert (
        ran.out.splitlines()[-1]
        == "Status     interrupted (provider_error: context_overflow)"
    )


def test_no_message_holds_text_of_the_question(indexing: Any, factai: Any) -> None:
    indexing(FILES)

    for ran in (
        ask(factai, replies=[ProviderError(ErrorKind.INVALID_REQUEST, status=400)]),
        ask(factai, environment={"FACTAI_MODEL_CONTEXT_TOKENS": "4096"}),
        ask(factai, "--fresh", replies=[ProviderError(ErrorKind.TRANSIENT)]),
    ):
        assert MARKER not in ran.err
