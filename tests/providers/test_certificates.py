"""Tests of the certificate check: nothing turns it off, an authority of the user is admitted."""

import http.server
import shutil
import ssl
import subprocess
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from factai.config.address import service_address
from factai.providers import CompletionRequest, ErrorKind, Message, ProviderError, Role
from factai.providers.adapters.local import LocalService

REQUEST = CompletionRequest(
    messages=(Message(Role.USER, "question"),), max_output_tokens=100, temperature=0
)


class EncryptedService:
    def __init__(self, port: int, certificate: Path, received: list[bytes]) -> None:
        self.port = port
        self.certificate = certificate
        self.received = received


@pytest.fixture
def encrypted_service(tmp_path: Path, replies: Any) -> Iterator[EncryptedService]:
    """A service with a certificate for the name `localhost`, signed by no known authority."""
    openssl = shutil.which("openssl")
    if openssl is None:
        pytest.skip("the certificate of the test is made with the openssl command")
    certificate, key = tmp_path / "certificate.pem", tmp_path / "key.pem"
    subprocess.run(  # noqa: S603 - fixed arguments, files of the test
        [
            openssl, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2",
            "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost",
            "-keyout", str(key), "-out", str(certificate),
        ],
        check=True,
        capture_output=True,
    )  # fmt: skip
    received: list[bytes] = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            received.append(self.rfile.read(int(self.headers["Content-Length"])))
            body = replies.chat_completion("over an encrypted connection")
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *arguments: object) -> None:
            """Nothing is written to the terminal of the tests."""

    class Server(http.server.ThreadingHTTPServer):
        daemon_threads = True

        def handle_error(self, request: object, client_address: object) -> None:
            """A client that refuses the certificate is what the tests look for."""

    server = Server(("127.0.0.1", 0), Handler)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(certificate, key)
    server.socket = context.wrap_socket(server.socket, server_side=True)
    thread = threading.Thread(
        target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True
    )
    thread.start()
    try:
        yield EncryptedService(server.server_port, certificate, received)
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def ask(host: str, port: int) -> Any:
    attempt = LocalService(service_address(f"https://{host}:{port}/v1"), "m", None)
    return attempt(REQUEST, 5, threading.Event())


def test_certificate_of_an_unknown_authority_is_refused_before_any_text_is_sent(
    encrypted_service: EncryptedService, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("SSL_CERT_FILE", raising=False)

    with pytest.raises(ProviderError) as failed:
        ask("localhost", encrypted_service.port)

    assert failed.value.kind is ErrorKind.TRANSIENT
    assert encrypted_service.received == []


def test_authority_the_user_names_in_the_environment_is_trusted(
    encrypted_service: EncryptedService, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SSL_CERT_FILE", str(encrypted_service.certificate))

    reply = ask("localhost", encrypted_service.port)

    assert reply.text == "over an encrypted connection"


def test_certificate_for_another_name_is_refused_even_from_a_trusted_authority(
    encrypted_service: EncryptedService, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The certificate names `localhost`; the address names the same machine otherwise."""
    monkeypatch.setenv("SSL_CERT_FILE", str(encrypted_service.certificate))

    with pytest.raises(ProviderError) as failed:
        ask("127.0.0.1", encrypted_service.port)

    assert failed.value.kind is ErrorKind.TRANSIENT
    assert encrypted_service.received == []
