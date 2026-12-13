"""What the tests of the protection share: secrets made for them, and a repository holding them."""

import base64
import hashlib
import string
from collections.abc import Callable
from dataclasses import dataclass

import pytest

ALNUM = string.ascii_letters + string.digits
HEX = "0123456789abcdef"
BECH32 = "QPZRY9X8GF2TVDW0S3JN54KHCE6MUA7L"


class Maker:
    """Makes secrets from a counter and SHA-256.

    The same on every machine and with every version of Python, which `random` does not
    promise; and no secret is written whole in the repository of factai.
    """

    def __init__(self, seed: str) -> None:
        self._seed = seed
        self._made = 0

    def chars(self, alphabet: str, length: int) -> str:
        """Characters of an alphabet, with a capital, a small letter and a digit if it has them."""
        while True:
            self._made += 1
            digest = b"".join(
                hashlib.sha256(f"{self._seed}:{self._made}:{block}".encode()).digest()
                for block in range(length // 32 + 1)
            )
            made = "".join(alphabet[byte % len(alphabet)] for byte in digest[:length])
            if all(
                any(one in made for one in kind)
                or not any(one in alphabet for one in kind)
                for kind in (
                    string.ascii_uppercase,
                    string.ascii_lowercase,
                    string.digits,
                )
            ):
                return made

    def credentials(self) -> str:
        """A user and a password in base64, for the `Basic` scheme."""
        pair = f"{self.chars(string.ascii_lowercase, 6)}:{self.chars(ALNUM, 14)}"
        return base64.b64encode(pair.encode()).decode()


# How each expression of the formats is written: what goes in the text, and what of it
# is reserved.
Written = tuple[str, str]


def _whole(make: Callable[[Maker], str]) -> Callable[[Maker], Written]:
    def written(maker: Maker) -> Written:
        made = make(maker)
        return made, made

    return written


def _address(maker: Maker) -> Written:
    pair = f"{maker.chars(string.ascii_lowercase, 6)}:{maker.chars(ALNUM, 14)}"
    return f"https://{pair}@db.example.com/main", pair


def _basic(maker: Maker) -> Written:
    credentials = maker.credentials()
    return f"Basic {credentials}", credentials


def _authorization(maker: Maker) -> Written:
    credentials = maker.credentials()
    return f'Authorization: "{credentials}"', credentials


def _bearer(maker: Maker) -> Written:
    token = maker.chars(HEX, 40)
    return f"Bearer {token}", token


def _scheme(maker: Maker) -> Written:
    token = maker.chars(HEX, 40)
    return f"Authorization: Token {token}", token


EXPRESSIONS: dict[str, Callable[[Maker], Written]] = {
    "aws": _whole(
        lambda m: "AKIA" + m.chars(string.ascii_uppercase + string.digits, 16)
    ),
    "github": _whole(lambda m: "ghp_" + m.chars(ALNUM, 36)),
    "slack": _whole(lambda m: "xoxb-" + m.chars(ALNUM, 24)),
    "google": _whole(lambda m: "AIza" + m.chars(ALNUM + "_-", 35)),
    "stripe": _whole(lambda m: "sk_live_" + m.chars(ALNUM, 24)),
    "anthropic": _whole(lambda m: "sk-ant-" + m.chars(ALNUM + "_-", 40)),
    "openai": _whole(lambda m: "sk-" + m.chars(ALNUM, 40)),
    "jwt": _whole(
        lambda m: (
            f"eyJ{m.chars(ALNUM, 20)}.eyJ{m.chars(ALNUM, 30)}.{m.chars(ALNUM, 43)}"
        )
    ),
    "gitlab": _whole(lambda m: "glpat-" + m.chars(ALNUM, 20)),
    "hugging face": _whole(lambda m: "hf_" + m.chars(string.ascii_letters, 34)),
    "databricks": _whole(lambda m: "dapi" + m.chars(HEX, 32)),
    "digitalocean": _whole(lambda m: "dop_v1_" + m.chars(HEX, 64)),
    "shopify": _whole(lambda m: "shpat_" + m.chars(HEX, 32)),
    "sendgrid": _whole(lambda m: f"SG.{m.chars(ALNUM, 22)}.{m.chars(ALNUM, 43)}"),
    "twilio": _whole(lambda m: "SK" + m.chars(HEX, 32)),
    "age": _whole(lambda m: "AGE-SECRET-KEY-1" + m.chars(BECH32, 58)),
    "credentials in an address": _address,
    "basic": _basic,
    "authorization": _authorization,
    "bearer": _bearer,
    "authorization scheme": _scheme,
}
KNOWN_TOKENS = list(EXPRESSIONS)[:16]


@dataclass(frozen=True)
class Planted:
    """A repository of secrets of every kind, and texts that resemble one and are not."""

    files: dict[str, str]
    # For each file, what the detection reserves of it, kind and text, in its order.
    reserved: dict[str, list[tuple[str, str]]]
    # The secrets planted that the detection does not reserve, with the reason.
    missed: dict[str, str]
    resembling: tuple[str, ...]

    def secrets(self) -> list[str]:
        return [text for found in self.reserved.values() for _, text in found]


def _planted() -> Planted:
    maker = Maker("planted")
    files: dict[str, str] = {}
    reserved: dict[str, list[tuple[str, str]]] = {}
    missed: dict[str, str] = {}

    def plant(path: str, text: str, *found: tuple[str, str]) -> None:
        files[path] = files.get(path, "") + text
        reserved.setdefault(path, []).extend(found)

    tokens = [EXPRESSIONS[name](maker)[0] for name in KNOWN_TOKENS]
    # A line Python cannot parse, and an escape it warns about: a library repeats them.
    plant(
        "src/broken.py",
        f'def broken(:\n    token = "{tokens[0]}"\n',
        ("known_token", tokens[0]),
    )
    # The letter of the escape and the `+` belong to the alphabet of base64: the longer
    # candidate of high entropy holds the token.
    plant(
        "src/escape.py",
        f'PATTERN = "\\d+{tokens[1]}"\n',
        ("high_entropy", f"d+{tokens[1]}"),
    )
    for number, token in enumerate(tokens[2:]):
        plant(
            "src/clients.py",
            f"client_{number} = connect('{token}')\n",
            ("known_token", token),
        )

    hexadecimal = {length: maker.chars(HEX, length) for length in (16, 32, 40, 64)}
    word = [maker.chars(ALNUM, 18) for _ in range(8)]
    assignments = (
        ("src/settings.py", 'DB_PASSWORD = "{}"\n', hexadecimal[16]),
        ("src/settings.py", 'api_key = "{}"\n', hexadecimal[32]),
        ("src/settings.py", 'client_secret = "{}"\n', hexadecimal[40]),
        ("src/settings.py", 'auth_token = "{}"\n', hexadecimal[64]),
        ("src/settings.py", 'PGPASSWORD = "{}"\n', word[1]),
        ("src/settings.py", 'if not settings:\n    password = "{}"\n', word[2]),
        ("deploy.ps1", '$env:APP_SECRET_KEY = "{}"\n', word[3]),
        (".env", "SECRET_KEY={}\n", word[4]),
        ("config.yml", "database:\n  password: {}\n", word[5]),
        ("setup.ini", "[service]\napi_key = {}\n", word[6]),
        (".netrc", "machine api.example.com login deploy password {}\n", word[7]),
    )
    for path, line, value in assignments:
        plant(path, line.format(value), ("secret_assignment", value))
    # The line starts with the assignment: its first word, prefix and quotes, is reserved.
    bytes_value = f"b'{word[0]}'"
    plant(
        "src/settings.py",
        f"API_TOKEN = {bytes_value}\n",
        ("secret_assignment", bytes_value),
    )

    headers = ("RSA PRIVATE KEY", "EC PRIVATE KEY", "PGP PRIVATE KEY BLOCK")
    for number in range(10):
        header = headers[number % 3]
        body = f"{maker.chars(ALNUM + '+/', 64)}\n{maker.chars(ALNUM + '+/', 40)}"
        key = f"-----BEGIN {header}-----\n{body}\n-----END {header}-----"
        if number == 9:
            # Without its last line a key is reserved to the end of the text.
            key = f"-----BEGIN {header}-----\n{body}\n"
        plant(
            f"keys/key{number}.txt",
            f"Key of the test service:\n{key}" + ("" if number == 9 else "\n"),
            ("private_key", key),
        )
    for number in range(10):
        address, pair = _address(maker)
        plant(
            "docs/services.md",
            f"- service {number}: {address}\n",
            ("url_credentials", pair),
        )
    for number in range(10):
        written, credentials = (_basic if number % 2 else _authorization)(maker)
        plant(
            "docs/headers.md",
            f"Header {number}: {written}\n",
            ("basic_credentials", credentials),
        )
    for number in range(10):
        written, token = (_scheme if number % 2 else _bearer)(maker)
        plant(
            "docs/api.md",
            f'Request {number}: curl -H "{written}" https://api.example.com\n',
            ("authorization_credentials", token),
        )
    # A maker of its own: the secrets of the other kinds do not change these.
    seeds = Maker("planted high entropy")
    for number in range(10):
        seed = seeds.chars(ALNUM + "+/", 32 + 4 * number)
        if number == 0:
            # Its characters repeat: 4.38 bits each, under the 4.5 the rule asks.
            plant("notes.txt", f"seed {number}: {seed}\n")
            missed[seed] = "high_entropy: 4.38 bits per character"
        else:
            plant("notes.txt", f"seed {number}: {seed}\n", ("high_entropy", seed))
    return Planted(files, reserved, missed, _RESEMBLING)


# Five texts for each case the detection leaves out on purpose.
_RESEMBLING = (
    *(f"commit {hashlib.sha256(str(n).encode()).hexdigest()[:40]}" for n in range(5)),
    "https://example.com/a/b?c=d",
    "/usr/local/lib/python3.13/site-packages",
    "C:\\Users\\anna\\AppData",
    "git@github.com:psf/requests.git",
    "https://anna@example.com/",
    "-----BEGIN CERTIFICATE-----\nMIIBszCCAVmgAwIBAgIU\n-----END CERTIFICATE-----",
    "-----BEGIN PUBLIC KEY-----\nMIIBIjANBgkqhkiG9w0B\n-----END PUBLIC KEY-----",
    "ssh-rsa AAAAB3NzaC1yc2EAAAADAQAB anna@host",
    "-----BEGIN RSA PUBLIC KEY-----",
    "-----BEGIN PGP PUBLIC KEY BLOCK-----",
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/",
    "abcdefghijklmnopqrstuvwxyz",
    "0123456789abcdefABCDEF",
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567",
    "!#$%&()*+,-./:;<=>?@[]^_{|}~",
    'password = "changeme"',
    'api_key = "<your-api-key>"',
    'token = "${GITHUB_TOKEN}"',
    'secret = "xxxxxxxxxxxx"',
    'password = "{{ password }}"',
    'author = "Anna Bianchi"',
    'auth_backend = "django.contrib.auth"',
    'authority = "certificate"',
    'oauth_url = "https://example.com/oauth"',
    'authenticated = "yes indeed"',
    "password: ${DB_PASSWORD}",
    "password = get_password(user)",
    "secret = settings.SECRET",
    "token = os.environ['TOKEN']",
    "password: [first, second]",
    "Basic authentication",
    "Basic usage of the client",
    "Basic setup",
    "Basic: see below",
    "Basic dGhpcyBpcyBub3Q=",
    "Authorization: Bearer {token}",
    "Authorization: Bearer $TOKEN",
    "Authorization: Bearer <your-token>",
    "Bearer authentication",
    "Authorization: Token placeholder",
    "Password: the word typed to sign in.",
    "Password: see the vault",
    "Password: required",
    "Password: a secret word",
    "Password: (optional)",
)


@pytest.fixture
def maker() -> Maker:
    return Maker("boundaries")


@pytest.fixture
def planted() -> Planted:
    return _planted()


@pytest.fixture
def expressions() -> dict[str, Callable[[Maker], Written]]:
    return EXPRESSIONS
