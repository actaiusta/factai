"""What the tests of the providers share: a service on this machine that answers as planned."""

import http.server
import json
import threading
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field

import pytest

PROXY_VARIABLES = (
    "http_proxy",
    "https_proxy",
    "all_proxy",
    "no_proxy",
    "HTTP_PROXY",
    "HTTPS_PROXY",
    "ALL_PROXY",
    "NO_PROXY",
)


@dataclass(frozen=True)
class Step:
    """How the service answers one request."""

    status: int = 200
    body: bytes = b""
    headers: Mapping[str, str] = field(default_factory=dict)
    # Seconds of silence before the answer.
    wait_s: float = 0.0
    # Seconds between one byte of the body and the next; 0 sends it whole.
    byte_every_s: float = 0.0
    # Bytes of the body sent before going silent for good; None sends them all.
    silent_after: int | None = None


@dataclass(frozen=True)
class Received:
    path: str
    headers: Mapping[str, str]
    body: bytes

    @property
    def said(self) -> dict[str, object]:
        """The body, which every provider interface writes as one JSON object."""
        written = json.loads(self.body)
        assert isinstance(written, dict)
        return written


class Service(http.server.ThreadingHTTPServer):
    """A service that records what it receives and answers by its plan."""

    daemon_threads = True

    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), _Handler)
        self.received: list[Received] = []
        self.stopping = threading.Event()
        self._steps: list[Step] = [Step()]
        self._lock = threading.Lock()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server_port}"

    def plan(self, *steps: Step) -> None:
        """Answer the next requests with these steps, in order; the last one repeats."""
        self._steps = list(steps)

    def step_for(self, received: Received) -> Step:
        with self._lock:
            self.received.append(received)
            return self._steps.pop(0) if len(self._steps) > 1 else self._steps[0]

    def handle_error(self, request: object, client_address: object) -> None:
        """A client that gives up is what the tests of the time limit look for."""


class _Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server: Service

    def do_POST(self) -> None:
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        step = self.server.step_for(Received(self.path, dict(self.headers), body))
        stopping = self.server.stopping
        try:
            if stopping.wait(step.wait_s):
                return
            self.send_response(step.status)
            for name, value in step.headers.items():
                self.send_header(name, value)
            self.send_header("Content-Length", str(len(step.body)))
            self.send_header("Connection", "close")
            self.end_headers()
            sent = step.body[: step.silent_after]
            if step.byte_every_s:
                for position in range(len(sent)):
                    self.wfile.write(sent[position : position + 1])
                    self.wfile.flush()
                    if stopping.wait(step.byte_every_s):
                        return
            else:
                self.wfile.write(sent)
                self.wfile.flush()
            if step.silent_after is not None:
                stopping.wait()
        except (BrokenPipeError, ConnectionResetError):
            pass
        finally:
            self.close_connection = True

    # Whatever the request: a redirect that is followed arrives as a GET.
    do_GET = do_POST

    def log_message(self, format: str, *arguments: object) -> None:
        """Nothing is written to the terminal of the tests."""


def _started() -> Iterator[Service]:
    service = Service()
    # Polled often: the default half second would be spent at the end of every test.
    thread = threading.Thread(
        target=service.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True
    )
    thread.start()
    try:
        yield service
    finally:
        service.stopping.set()
        service.shutdown()
        service.server_close()
        thread.join()


@pytest.fixture
def service() -> Iterator[Service]:
    yield from _started()


@pytest.fixture
def other_service() -> Iterator[Service]:
    """A second service: where a request must not arrive, or a proxy."""
    yield from _started()


@pytest.fixture(autouse=True)
def no_proxy_in_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """The machine that runs the tests may name a proxy: a test names its own."""
    for variable in PROXY_VARIABLES:
        monkeypatch.delenv(variable, raising=False)


def chat_completion(
    text: str | None = "ok",
    finish_reason: str | None = "stop",
    usage: Mapping[str, object] | None = None,
) -> bytes:
    """A reply in the `chat/completions` form of OpenAI and of compatible services."""
    completion: dict[str, object] = {
        "id": "c1",
        "object": "chat.completion",
        "created": 0,
        "model": "m",
        "choices": [
            {
                "index": 0,
                "finish_reason": finish_reason,
                "message": {"role": "assistant", "content": text},
            }
        ],
    }
    if usage is not None:
        completion["usage"] = usage
    return json.dumps(completion).encode()


def anthropic_message(
    text: str = "ok",
    stop_reason: str | None = "end_turn",
    usage: Mapping[str, object] | None = None,
) -> bytes:
    """A reply in the form of the Messages interface of Anthropic."""
    return json.dumps(
        {
            "id": "msg_1",
            "type": "message",
            "role": "assistant",
            "model": "m",
            "content": [
                {"type": "thinking", "thinking": "hidden", "signature": "s"},
                {"type": "text", "text": text},
            ],
            "stop_reason": stop_reason,
            "stop_sequence": None,
            "usage": usage or {"input_tokens": 12, "output_tokens": 3},
        }
    ).encode()


def gemini_reply(
    text: str = "ok",
    finish_reason: str | None = "STOP",
    usage: Mapping[str, object] | None = None,
) -> bytes:
    """A reply in the form of the `generateContent` interface of Gemini."""
    candidate: dict[str, object] = {
        "content": {
            "role": "model",
            "parts": [{"text": "hidden", "thought": True}, {"text": text}],
        }
    }
    if finish_reason is not None:
        candidate["finishReason"] = finish_reason
    return json.dumps(
        {
            "candidates": [candidate],
            "usageMetadata": usage
            or {"promptTokenCount": 12, "candidatesTokenCount": 3},
        }
    ).encode()


@pytest.fixture
def replies() -> type["Replies"]:
    return Replies


class Replies:
    """The bodies a service sends, for the tests that plan them."""

    chat_completion = staticmethod(chat_completion)
    anthropic_message = staticmethod(anthropic_message)
    gemini_reply = staticmethod(gemini_reply)
    Step = Step
