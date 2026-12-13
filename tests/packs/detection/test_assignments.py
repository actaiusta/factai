"""Tests of the values given to a name that says they are secret."""

import pytest

from factai.packs import CandidateKind, detect

NBSP = "\u00a0"
VALUE = "Girasole2019!x"
WORD = "k9Xw2LmQ8rTz"


def reserved(text: str) -> list[tuple[CandidateKind, str]]:
    return [(found.kind, text[found.start : found.end]) for found in detect(text)]


def secret(value: str) -> list[tuple[CandidateKind, str]]:
    return [(CandidateKind.SECRET_ASSIGNMENT, value)]


@pytest.mark.parametrize(
    "name",
    [
        "password",
        "PASSWD",
        "db_pwd",
        "client-secret",
        "auth.token",
        "apikey",
        "API_KEY",
        "apiKey",
        "accessKey",
        "aws_access_key_id",
        "private_key",
        "secretKey",
        "credential",
        "CREDENTIALS",
        "passphrase",
        "HMAC",
        "PGPASSWORD",
        "mysecret",
        "authtoken",
        "rootpasswd",
        "api__key",
    ],
)
def test_name_made_of_words_that_name_a_secret_reserves_its_value(name: str) -> None:
    assert reserved(f'{name} = "{VALUE}"\n') == secret(VALUE)


@pytest.mark.parametrize(
    "name",
    [
        "username",
        "tokenizer",
        "secretary",
        "passwords",
        "secrets",
        "key",
        "api",
        "keyApi",
        "private",
        "accesskey",
        "pass",
        "tokens",
    ],
)
def test_name_that_only_resembles_a_secret_one_leaves_its_value_in_view(
    name: str,
) -> None:
    assert reserved(f'{name} = "{VALUE}"\n') == []


@pytest.mark.parametrize(
    "text",
    [
        'DB_PASSWORD = "{}"',
        "DB_PASSWORD='{}'",
        'password: str = "{}"',
        'password: Optional[str] = "{}"',
        '"api_key": "{}",',
        "connect(token=b'{}')",
        'connect(token=rb"{}")',
        'password:\n    "{}"',
        'call(password="{}")',
        '    secret_key   =   "{}"',
        '令password = "{}"',
    ],
)
def test_quoted_value_of_a_secret_name_is_reserved_without_its_quotes(
    text: str,
) -> None:
    assert reserved(text.format(VALUE)) == secret(VALUE)


@pytest.mark.parametrize(
    "text",
    [
        'password = "short"',
        'password = "changeme"',
        'password = "CHANGEME"',
        'password = "<your-password>"',
        'password = "${DB_PASSWORD}"',
        'password = "{{ password }}"',
        'password = "xxxxxxxxxx"',
        'password = "**********"',
        'password = "' + VALUE + "\n" + '"',
        'help = "the password is in the vault"',
        'my_password_hint = other = "' + VALUE + '"',
    ],
)
def test_quoted_value_that_is_short_or_a_placeholder_stays_in_view(text: str) -> None:
    assert reserved(text) == []


@pytest.mark.parametrize(
    "value",
    [
        "<Girasole2019",
        "Girasole2019>",
        "${Girasole2019",
        "{{Girasole2019}",
        "xxxxxxxxxxxy",
        "changeme2019",
        "x*x*x*x*x*x*",
    ],
)
def test_value_that_only_resembles_a_placeholder_is_reserved(value: str) -> None:
    assert reserved(f'password = "{value}"\n') == secret(value)


# Quotes written with a backslash: JSON in a string of Python or of JSON, and every
# line of code in a notebook, which keeps its cells as strings of JSON.
ESCAPED = [
    'body = "{\\"password\\": \\"%s\\"}"',
    '{"payload": "{\\"api_key\\": \\"%s\\"}"}',
    '    "db = {\\"client_secret\\": \\"%s\\"}\\n",',
    "s = '{\\'password\\': \\'%s\\'}'",
    'run "export TOKEN=\\"%s\\""',
    'h = {"password": \\"%s\\"}',
]


@pytest.mark.parametrize("text", ESCAPED)
def test_value_between_escaped_quotes_is_reserved_without_quotes_or_backslashes(
    text: str,
) -> None:
    assert reserved(text % VALUE) == secret(VALUE)


@pytest.mark.parametrize(
    "text",
    [
        'body = "{\\"password\\": \\"short\\"}"',
        'body = "{\\"password\\": \\"changeme\\"}"',
        'body = "{\\"password\\": \\"<your-password>\\"}"',
        'body = "{\\"username\\": \\"' + VALUE + '\\"}"',
        'body = "{\\"password\\": \\"' + VALUE + '\\n\\"}"',
    ],
)
def test_escaped_value_that_is_short_a_placeholder_or_not_secret_stays_in_view(
    text: str,
) -> None:
    assert reserved(text) == []


def test_assignment_in_a_notebook_cell_is_reserved_whole() -> None:
    """The rule of unquoted values takes it too: the two candidates merge."""
    text = f'    "password = \\"{VALUE}\\"\\n",\n'

    (found,) = reserved(text)

    assert VALUE in found[1]


def test_message_written_under_a_condition_on_a_secret_name_stays_in_view() -> None:
    """The name ends a condition, it is not assigned: the message is not its value."""
    text = "elif not password:\n    error = 'Password is required.'\n"

    assert reserved(text) == []


def test_assignment_on_the_line_after_a_condition_is_still_examined() -> None:
    text = f'if not settings:\n    password = "{VALUE}"\n'

    assert reserved(text) == secret(VALUE)


def test_assignment_after_a_discarded_match_is_still_examined() -> None:
    """In PowerShell: `env` is read first, with the rest of the line as its type."""
    text = f'$env:APP_SECRET_KEY = "{VALUE}"\n'

    assert reserved(text) == secret(VALUE)


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("POSTGRES_PASSWORD: postgres\n", "postgres"),
        ("# database\nPOSTGRES_USER: app\nPOSTGRES_PASSWORD: postgres\n", "postgres"),
        (f"export API_TOKEN={WORD}\n", WORD),
        (f"  - password: {WORD}\n", WORD),
        (f"'password': {WORD}\n", WORD),
        (f"password = {WORD}  # the test database\n", WORD),
        (f"password = {WORD}  # see vault.get(name)\n", WORD),
        (f"Password: {WORD} is the one set at the first start\n", WORD),
        (f"SECRET_KEY={WORD}\r\n", WORD),
        (f"password: !vault {WORD}\n", WORD),
        (f"password: &shared {WORD}\n", WORD),
        (f"password=#{WORD}\n", f"#{WORD}"),
        (f"password: !{WORD}\n", f"!{WORD}"),
        ("PASSWORD = db_admin_value\n", "db_admin_value"),
        ("password: p@ss-w0rd!;\n", "p@ss-w0rd!;"),
    ],
)
def test_first_word_of_an_unquoted_value_is_reserved(text: str, value: str) -> None:
    """In YAML and in `.env` files a value has no quotes; in a glossary prose follows."""
    assert reserved(text) == secret(value)


def test_bytes_literal_that_starts_a_line_is_reserved_with_prefix_and_quotes() -> None:
    """The line is also read as an unquoted value, whose first word is the whole literal."""
    literal = f"b'{VALUE}'"

    assert reserved(f"token = {literal}\n") == secret(literal)


def test_word_after_a_yaml_tag_and_a_space_that_is_not_ascii_is_reserved() -> None:
    value = f"!vault{NBSP}{WORD}"

    assert reserved(f"password: {value}\n") == secret(value)


@pytest.mark.parametrize(
    "line",
    [
        "password: # set in the environment",
        "password: #set-in-the-environment",
        "password:",
        "password:\r",
        "password: $POSTGRES_PASSWORD",
        "password: <generated at every deploy",
        "password: =rest_of_the_value",
        "token: ${{ secrets.DEPLOY_TOKEN }}",
        "password: [first, second]",
        "password: {from: vault}",
        "password: (see the wiki page)",
        "password: <password>",
        "password == other_password",
        "password = get_password()",
        "token = tokens[0]wxyz",
        "secret = first_part + second_part",
        "token => value_of_token",
        "password = value -> other_value",
        "password = other_value->field",
        "token = long_value=>other_value",
        "secret = left_value == right_value",
        "self.password = password",
        "password = settings.DB_PASS",
        "password = other_value,",
        "password = other_value;",
        "api_key = api_key",
        "password: admin",
        "password: changeme",
        "password: xxxxxxxxxx",
        "the password: " + WORD,
        "username: " + WORD,
        "password " + WORD,
    ],
)
def test_unquoted_value_that_is_code_a_reference_or_short_stays_in_view(
    line: str,
) -> None:
    assert reserved(line + "\n") == []


@pytest.mark.parametrize(
    ("text", "password"),
    [
        ("machine example.com login anna password hunter2\n", "hunter2"),
        ("machine example.com\n  login anna\n  password hunter2\n", "hunter2"),
        ("machine example.com password hunter2\n", "hunter2"),
        ("令machine example.com login anna password hunter2\n", "hunter2"),
        (
            f"machine example.com login anna password hun{NBSP}ter2\n",
            f"hun{NBSP}ter2",
        ),
    ],
)
def test_password_of_a_netrc_entry_is_reserved_whatever_its_length(
    text: str, password: str
) -> None:
    assert reserved(text) == secret(password)


@pytest.mark.parametrize(
    "text",
    [
        "machine example.com login anna password <password>\n",
        "machine example.com login anna password changeme\n",
        "machines example.com login anna password hunter2\n",
        "submachine example.com login anna password hunter2\n",
        "a machine with a login and a password is needed\n",
    ],
)
def test_text_that_is_not_a_netrc_entry_with_a_password_stays_in_view(
    text: str,
) -> None:
    assert reserved(text) == []
