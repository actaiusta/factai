"""Tests of the control lines of a Python unit: the lines that decide whether a cited text runs."""

import pytest

from factai.packs import Controlled, ParseRefused, Span, named_units
from factai.packs.formats.python import PYTHON


def control_of(text: str, unit: str, *cited: str) -> list[list[str]]:
    """Return, for each cited text, its control lines as written, without their indentation."""
    units = {one.name: one for one in named_units(PYTHON.parse(text), text, (), PYTHON)}
    span = units[unit].span
    asked = []
    for one in cited:
        start = text.index(one, span.start)
        asked.append(Controlled(span, Span(start, start + len(one))))
    assert PYTHON.control is not None
    found = PYTHON.control(text, tuple(asked))
    return [[text[line.start : line.end].strip() for line in lines] for lines in found]


def test_a_condition_around_the_cited_text_decides_it() -> None:
    text = "def unit(x):\n    if x:\n        act()\n"

    assert control_of(text, "unit", "act()") == [["if x:"]]


def test_a_branch_after_others_is_decided_by_all_the_earlier_conditions() -> None:
    text = (
        "def unit(x):\n"
        "    if x == 1:\n        one()\n"
        "    elif x == 2:\n        two()\n"
        "    else:\n        other()\n"
    )

    assert control_of(text, "unit", "two()", "other()") == [
        ["if x == 1:", "elif x == 2:"],
        ["if x == 1:", "elif x == 2:", "else:"],
    ]


def test_a_condition_written_on_several_lines_is_given_whole() -> None:
    text = (
        "def unit(x, y):\n    if (\n        x\n        and y\n    ):\n        act()\n"
    )

    assert control_of(text, "unit", "act()") == [["if (", "x", "and y", "):"]]


@pytest.mark.parametrize(
    ("loop", "header"),
    [
        ("for item in items:", "for item in items:"),
        ("while waiting():", "while waiting():"),
        ("async for item in items:", "async for item in items:"),
    ],
)
def test_a_loop_decides_its_body_and_with_its_else_the_else(
    loop: str, header: str
) -> None:
    text = f"async def unit(items):\n    {loop}\n        act()\n    else:\n        done()\n"

    assert control_of(text, "unit", "act()", "done()") == [[header], [header, "else:"]]


def test_the_handlers_of_an_exception_are_tried_in_order() -> None:
    text = (
        "def unit():\n"
        "    try:\n        act()\n"
        "    except KeyError:\n        missing()\n"
        "    except (ValueError, TypeError) as error:\n        wrong(error)\n"
        "    else:\n        fine()\n"
        "    finally:\n        close()\n"
    )

    assert control_of(text, "unit", "act()", "wrong(error)", "fine()", "close()") == [
        ["try:"],
        [
            "try:",
            "act()",
            "except KeyError:",
            "except (ValueError, TypeError) as error:",
        ],
        ["try:", "else:"],
        ["try:", "finally:"],
    ]


def test_a_handler_is_decided_by_the_code_it_guards() -> None:
    """What may raise is the body of the `try`: shown whole, but blank lines and comments."""
    text = (
        "def unit(pool, url):\n"
        "    try:\n"
        "        # Opened here.\n"
        "        response = pool.open(\n"
        "            url,\n"
        "        )\n"
        "\n"
        "        response.read()\n"
        "    except TimeoutError:\n"
        "        retry()\n"
    )

    assert control_of(text, "unit", "retry()") == [
        [
            "try:",
            "response = pool.open(",
            "url,",
            ")",
            "response.read()",
            "except TimeoutError:",
        ]
    ]


def test_a_context_manager_frames_its_body() -> None:
    text = "def unit(path):\n    with open(path) as file:\n        read(file)\n"

    assert control_of(text, "unit", "read(file)") == [["with open(path) as file:"]]


def test_a_case_is_decided_by_the_cases_before_it() -> None:
    text = (
        "def unit(command):\n"
        "    match command:\n"
        "        case 1:\n            one()\n"
        "        case n if n > 1:\n            many(n)\n"
    )

    assert control_of(text, "unit", "many(n)") == [
        ["match command:", "case 1:", "case n if n > 1:"]
    ]


def test_an_earlier_exit_decides_whether_what_follows_runs() -> None:
    """A `return` or `raise` written before the cited text, and what leads to it."""
    text = (
        "def unit(path, missing_ok):\n"
        "    try:\n        found = stat(path)\n"
        "    except OSError:\n"
        "        if missing_ok:\n            return None\n"
        "        raise\n"
        "    use(found)\n"
    )

    assert control_of(text, "unit", "use(found)") == [
        ["try:", "except OSError:", "if missing_ok:"]
    ]


def test_an_assertion_before_the_cited_text_is_an_exit() -> None:
    text = "def unit(x):\n    assert x > 0, 'positive'\n    act(x)\n"

    assert control_of(text, "unit", "act(x)") == [["assert x > 0, 'positive'"]]


def test_the_exits_of_the_loop_around_the_cited_text_decide_it() -> None:
    text = (
        "def unit(keys):\n"
        "    for key in keys:\n"
        "        if skipped(key):\n            continue\n"
        "        for other in keys:\n"
        "            if other:\n                break\n"
        "        use(key)\n"
    )

    assert control_of(text, "unit", "use(key)") == [
        ["for key in keys:", "if skipped(key):"]
    ]


def test_the_exits_of_a_function_defined_inside_do_not_decide_the_cited_text() -> None:
    text = (
        "def unit():\n"
        "    def inner():\n        return 1\n"
        "    if ready():\n        use(inner)\n"
    )

    assert control_of(text, "unit", "use(inner)") == [["if ready():"]]


def test_a_call_that_never_returns_is_not_known_as_an_exit() -> None:
    """The syntax does not say that `fail` raises: the reader is not told it does."""
    text = "def unit(x):\n    if bad(x):\n        fail(x)\n    use(x)\n"

    assert control_of(text, "unit", "use(x)") == [[]]


def test_lines_outside_the_unit_are_not_its_control_lines() -> None:
    text = "if FLAG:\n    def unit(x):\n        if x:\n            act()\n"

    assert control_of(text, "unit", "act()") == [["if x:"]]


def test_a_cited_text_that_starts_at_a_condition_does_not_repeat_it() -> None:
    text = "def unit(x):\n    if x:\n        act()\n"

    assert control_of(text, "unit", "if x:\n        act()") == [[]]


def test_a_cited_text_across_two_blocks_is_decided_by_both() -> None:
    text = "def unit(x):\n    if x:\n        first()\n    if not x:\n        second()\n"

    assert control_of(text, "unit", "first()\n    if not x:\n        second()") == [
        ["if x:"]
    ]


def test_a_text_that_is_not_python_has_no_control_lines() -> None:
    assert PYTHON.control is not None
    with pytest.raises(ParseRefused):
        PYTHON.control("def unit(:\n", (Controlled(Span(0, 10), Span(0, 3)),))


def test_a_header_on_the_line_of_the_cited_text_is_already_shown() -> None:
    text = "def unit(a, b):\n    if (a\n            and b): act()\n"

    assert control_of(text, "unit", "act()") == [["if (a"]]


def test_a_cited_comment_inside_a_block_is_decided_by_the_block() -> None:
    text = "def unit(x):\n    if x:\n        # Only when asked.\n        act()\n"

    assert control_of(text, "unit", "# Only when asked.") == [["if x:"]]


HANDLER_THEN_RETURN = (
    "def unit(quiet):\n    try:\n        act()\n    except Exception:\n"
    "        if not quiet:\n            raise\n        log()\n    return done\n"
)
FROM_THE_HANDLER = "except Exception:\n        if not quiet:\n            raise\n        log()\n    return done"
IF_ELSE = "def unit(ready):\n    if ready:\n        go()\n    else:\n        wait()\n"


@pytest.mark.parametrize(
    ("text", "cited", "expected"),
    [
        # From the keyword of a handler to after its `try`: the handler is cited.
        (HANDLER_THEN_RETURN, FROM_THE_HANDLER, ["try:", "act()"]),
        (IF_ELSE, "else:", ["if ready:"]),
    ],
)
def test_a_cited_text_that_starts_at_the_keyword_of_a_branch_is_decided_as_that_branch(
    text: str, cited: str, expected: list[str]
) -> None:
    assert control_of(text, "unit", cited) == [expected]
