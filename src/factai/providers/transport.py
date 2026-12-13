"""One HTTP request to a service chosen by the user, with the standard library alone."""

import http.client
import ssl
import threading
import urllib.error
import urllib.request
from collections.abc import Mapping
from dataclasses import dataclass

from .api import MAX_REPLY_BYTES
from .errors import ErrorKind, ProviderError

_PIECE_BYTES = 64 * 1024


@dataclass(frozen=True)
class Answer:
    """What a service answered: a reply, or a refusal with its reason."""

    status: int
    # At most the bytes factai reads of a reply, and one more if the service sent more.
    body: bytes
    retry_after: str | None

    @property
    def is_reply(self) -> bool:
        return http.client.OK <= self.status < http.client.MULTIPLE_CHOICES

    @property
    def is_too_large(self) -> bool:
        return len(self.body) > MAX_REPLY_BYTES


def post(
    url: str,
    headers: Mapping[str, str],
    body: bytes,
    *,
    time_left_s: float,
    left_behind: threading.Event,
    direct: bool,
) -> Answer:
    """Send a body and return the answer, whatever its status.

    ``direct`` sends the request to the host itself, even when the environment
    names a proxy. Raises ProviderError when the service cannot be reached, breaks
    the connection or is too slow.
    """
    if not url.startswith(("http://", "https://")):
        raise ValueError("not the address of a service")
    request = urllib.request.Request(  # noqa: S310 - the scheme is checked above
        url, data=body, headers=dict(headers), method="POST"
    )
    try:
        try:
            answer = _opener(direct).open(request, timeout=time_left_s)
        except urllib.error.HTTPError as refused:
            # A refusal is an answer too: its status and its body say why.
            answer = refused
        with answer:
            return Answer(
                status=answer.status,
                body=_read(answer, left_behind),
                retry_after=answer.headers.get("Retry-After"),
            )
    except TimeoutError:
        raise ProviderError(ErrorKind.TIMEOUT) from None
    except urllib.error.URLError as error:
        if isinstance(error.reason, TimeoutError):
            raise ProviderError(ErrorKind.TIMEOUT) from None
        raise ProviderError(ErrorKind.TRANSIENT) from None
    except (http.client.HTTPException, OSError):
        # Not chained: the error of a connection may quote what the service sent.
        raise ProviderError(ErrorKind.TRANSIENT) from None


def _opener(direct: bool) -> urllib.request.OpenerDirector:
    """Return what opens the request: nothing in it follows a redirect.

    A redirect would send the text and the key to a host the user did not choose.
    """
    opener = urllib.request.OpenerDirector()
    if not direct:
        # With a proxy in the environment and no exception for it, the standard
        # library sends through the proxy a request to `localhost` too.
        opener.add_handler(urllib.request.ProxyHandler())
    opener.add_handler(urllib.request.HTTPHandler())
    # The default context checks the certificate and the name of the host.
    opener.add_handler(
        urllib.request.HTTPSHandler(context=ssl.create_default_context())
    )
    opener.add_handler(urllib.request.HTTPDefaultErrorHandler())
    opener.add_handler(urllib.request.HTTPErrorProcessor())
    return opener


def _read(
    answer: http.client.HTTPResponse | urllib.error.HTTPError,
    left_behind: threading.Event,
) -> bytes:
    pieces = []
    wanted = MAX_REPLY_BYTES + 1
    while wanted > 0 and not left_behind.is_set():
        piece = answer.read1(min(wanted, _PIECE_BYTES))
        if not piece:
            break
        pieces.append(piece)
        wanted -= len(piece)
    return b"".join(pieces)
