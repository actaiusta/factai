"""Tests of where a request to a service chosen by the user goes when a proxy is named."""

from typing import Any

import pytest

from factai.config import ModelSettings
from factai.config import Provider as ServiceName
from factai.config.address import service_address
from factai.providers import CompletionRequest, Message, Role, provider_for

REQUEST = CompletionRequest(
    messages=(Message(Role.USER, "question"),), max_output_tokens=100, temperature=0
)


def settings(address: str) -> ModelSettings:
    return ModelSettings(
        provider=ServiceName.LOCAL,
        name="m",
        context_tokens=4096,
        max_output_tokens=None,
        temperature=0,
        key_env=None,
        address=service_address(address),
        timeout_s=5,
    )


@pytest.mark.parametrize("host", ["localhost", "127.0.0.1", "LOCALHOST"])
def test_request_to_this_machine_does_not_go_through_the_proxy(
    host: str,
    service: Any,
    other_service: Any,
    replies: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The standard library would send it to the proxy: the text would leave the machine."""
    monkeypatch.setenv("http_proxy", other_service.url)
    monkeypatch.setenv("HTTP_PROXY", other_service.url)
    service.plan(replies.Step(body=replies.chat_completion()))
    address = f"http://{host}:{service.server_port}/v1"

    provider_for(settings(address), {}).complete(REQUEST)

    assert other_service.received == []
    assert len(service.received) == 1


def test_request_to_another_machine_goes_through_the_proxy_of_the_environment(
    other_service: Any, replies: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The proxy stands for the network: the host does not exist on this machine."""
    monkeypatch.setenv("http_proxy", other_service.url)
    other_service.plan(replies.Step(body=replies.chat_completion("through the proxy")))

    reply = provider_for(settings("http://ollama:11434/v1"), {}).complete(REQUEST)

    assert reply.text == "through the proxy"
    assert other_service.received[0].path == "http://ollama:11434/v1/chat/completions"
