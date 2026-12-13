"""Tests of the units of a Python document, against lists written beside the documents."""

import sys
import traceback
from pathlib import Path

import pytest

from factai.packs import ParseRefused, Unit, named_units, verify
from factai.packs.formats.python import PYTHON

CASES = Path(__file__).parent / "cases"


def units_of(text: str) -> tuple[Unit, ...]:
    tree = PYTHON.parse(text)
    verify(tree, len(text), PYTHON)
    return named_units(tree, text, (), PYTHON)


def texts_of(text: str) -> dict[str | None, str]:
    return {unit.name: text[unit.span.start : unit.span.end] for unit in units_of(text)}


def subtypes_of(text: str) -> dict[str | None, str]:
    return {unit.name: unit.subtype for unit in units_of(text)[1:]}


@pytest.mark.parametrize("case", ["definitions", "merges", "alternatives"])
def test_units_of_a_document_are_those_listed_beside_it(case: str) -> None:
    """Each line of the list: name, subtype, first and last line of the unit."""
    text = (CASES / f"{case}.py.txt").read_text()

    listed = [
        f"{unit.name}\t{unit.subtype}\t"
        f"{text.count(chr(10), 0, unit.span.start) + 1}-"
        f"{text.count(chr(10), 0, unit.span.end) + 1}"
        for unit in units_of(text)[1:]
    ]

    assert listed == (CASES / f"{case}.units").read_text().splitlines()


def test_unit_goes_from_its_first_decorator_to_its_last_statement() -> None:
    """Comments around a definition are not part of it; its documentation is."""
    function = (
        "@first\n@second(argument)\ndef documented():\n"
        '    """Says what it does."""\n    return 1'
    )
    text = f"# above\n{function}  # beside\n# below\nother = 2\n"

    assert texts_of(text) == {None: text, "documented": function, "other": "other = 2"}


@pytest.mark.parametrize(
    "decorated",
    [
        "@  spaced\ndef unit(): pass",
        "@(parenthesised)\ndef unit(): pass",
        "@\\\n  continued\ndef unit(): pass",
        "@(\n  on_its_line\n)\nclass unit: pass",
        "@first.second[0](third)\nasync def unit(): pass",
    ],
)
def test_unit_starts_at_the_sign_of_its_first_decorator(decorated: str) -> None:
    text = f"before = 1\n{decorated}\n"

    assert texts_of(text)["unit"] == decorated


@pytest.mark.parametrize(
    ("line_end", "label"),
    [("\n", "line feeds"), ("\r\n", "both"), ("\r", "carriage returns")],
)
def test_units_are_where_they_are_written_whatever_ends_the_lines(
    line_end: str, label: str
) -> None:
    """Python counts three line ends; a position counted with one alone falls elsewhere."""
    lines = [
        "first = 1",
        "def second():",
        "    return 2",
        "",
        "class Third:",
        "    x = 3",
    ]
    text = line_end.join(lines) + line_end

    assert texts_of(text) == {
        None: text,
        "first": "first = 1",
        "second": line_end.join(lines[1:3]),
        "Third": line_end.join(lines[4:6]),
        "Third.x": "x = 3",
    }


def test_units_after_characters_of_several_bytes_are_where_they_are_written() -> None:
    """The syntax tree counts columns in bytes, a text in characters."""
    text = (
        'città = "àèìòù"; paese = "\U0001f1ee\U0001f1f9"; x = 1\n'
        'class Più:\n    "\u4ee4\u724c"; località = "è"; y = 2\n'
        "    def après(self): pass  # \u00e9\n"
    )

    assert texts_of(text) == {
        None: text,
        "città": 'città = "àèìòù"',
        "paese": 'paese = "\U0001f1ee\U0001f1f9"',
        "x": "x = 1",
        "Più": text[text.index("class") : text.index("pass") + 4],
        "Più.località": 'località = "è"',
        "Più.y": "y = 2",
        "Più.après": "def après(self): pass",
    }


def test_form_feed_and_tabs_do_not_move_what_follows_them() -> None:
    text = "\x0cfirst = 1\nif first:\n\tsecond = 2\n\x0c\n\tdef third(): pass\n"

    assert texts_of(text) == {
        None: text,
        "first": "first = 1",
        "second": "second = 2",
        "third": "def third(): pass",
    }


def test_name_is_taken_as_it_is_written_in_the_document() -> None:
    """Python reads `\ufb01le` as `file`: the name of the unit is what the document shows."""
    text = "def \ufb01le(): pass\nclass \\\n    Wrapped: pass\nasync   def spaced(): pass\n"

    assert list(subtypes_of(text)) == ["\ufb01le", "Wrapped", "spaced"]


@pytest.mark.parametrize(
    ("statement", "subtype"),
    [
        ("X: 'TypeAlias' = int", "constant"),
        ("X: typing.TypeAlias = int", "alias"),
        ("x = typing.NewType('x', int)", "alias"),
        ("x = ParamSpec('x')", "alias"),
        ("x = TypeVarTuple('x')", "alias"),
        ("x = t.Callable[..., int]", "alias"),
        ("x = Literal['a', 'b']", "alias"),
        ("x = Annotated[int, 'unit']", "alias"),
        ("x = Dict[str, int]", "alias"),
        ("x = FrozenSet[int]", "alias"),
        ("x = dict[str, int]", "variable"),
        ("x = TypeVar", "variable"),
        ("x = make(TypeVar)", "variable"),
        ("x = Union", "variable"),
        ("x: Callable = lambda: 1", "function"),
        ("(x) = 1", "variable"),
        ("(x): int = 1", "variable"),
        ("X = 1", "constant"),
        ("X1_ = 1", "constant"),
        ("Xy = 1", "variable"),
        ("\u00c9T\u00c9 = 1", "constant"),
        ("_1 = 1", "variable"),
    ],
)
def test_assignment_to_one_name_is_a_unit_of_the_subtype_its_form_says(
    statement: str, subtype: str
) -> None:
    assert list(subtypes_of(f"import typing\n{statement}\n").values()) == [subtype]


@pytest.mark.parametrize(
    "statement",
    [
        "a = b = 1",
        "a, b = 1, 2",
        "[a] = [1]",
        "*a, = [1]",
        "a += 1",
        "a.b = 1",
        "a[0] = 1",
        "a.b: int = 1",
        "(a := 1)",
        "import a",
        "from a import b",
        "for a in (): pass",
        "with a as b: pass",
        "del a",
        "global a",
    ],
)
def test_statement_that_does_not_assign_exactly_one_name_is_not_a_unit(
    statement: str,
) -> None:
    assert subtypes_of(f"a = b = None\n{statement}\n") == {}


def test_assignment_inside_a_function_is_not_a_unit_and_one_in_its_class_is() -> None:
    text = "def f():\n    local = 1\n    class C:\n        member = 2\n    if local:\n        other = 3\n"

    assert subtypes_of(text) == {
        "f": "function",
        "f.C": "class",
        "f.C.member": "variable",
    }


def test_function_declared_again_after_its_signatures_is_another_unit() -> None:
    text = (
        "@overload\ndef f(x: int) -> int: ...\n"
        "def f(x): return x\n"
        "def f(x): return -x\n"
    )

    assert texts_of(text) == {
        None: text,
        "f": "@overload\ndef f(x: int) -> int: ...\ndef f(x): return x",
        "f~2": "def f(x): return -x",
    }


def test_condition_around_a_function_does_not_label_what_the_function_contains() -> (
    None
):
    """A label is the condition between a unit and its container, not one further out."""
    text = "if fast:\n    def f():\n        def g(): pass\n        def g(): pass\n"

    assert list(subtypes_of(text)) == ["f", "f.g", "f.g~2"]


def test_setter_of_a_property_of_another_class_is_a_method() -> None:
    """`@Base.value.setter` writes a property this class does not define."""
    text = "class C(Base):\n    @Base.value.setter\n    def value(self, new): pass\n"

    assert subtypes_of(text) == {"C": "class", "C.value": "method"}


def test_every_subtype_has_the_kind_that_says_how_the_code_uses_the_unit() -> None:
    assert {subtype: kind.value for subtype, kind in PYTHON.subtypes.items()} == {
        "module": "namespace",
        "class": "type",
        "function": "callable",
        "method": "callable",
        "inner_function": "callable",
        "property": "value",
        "alias": "type",
        "constant": "value",
        "variable": "value",
    }


@pytest.mark.skipif(
    sys.version_info < (3, 12), reason="the statement is of Python 3.12"
)
def test_type_statement_is_an_alias() -> None:
    text = "type Pair[T] = tuple[T, T]\nclass Box[T]:\n    type Item = T\n"

    assert subtypes_of(text) == {"Pair": "alias", "Box": "class", "Box.Item": "alias"}


@pytest.mark.skipif(
    sys.version_info >= (3, 12), reason="Python 3.12 knows the statement"
)
def test_document_written_for_a_later_python_is_refused() -> None:
    with pytest.raises(ParseRefused):
        PYTHON.parse("type Pair[T] = tuple[T, T]\n")


@pytest.mark.parametrize(
    "text",
    [
        "def unfinished(:\n",
        "print 'written for Python 2'\n",
        "    indented = 1\n",
        "if x:\n\ty = 1\n        z = 2\n",
        "x = 1\x00\n",
        "x = " + "(" * 400 + ")" * 400 + "\n",
        "x = " + "-" * 100_000 + "1\n",
        "x = " + "a." * 50_000 + "b\n",
        "PLANTED = 'sk-ant-api03-PLANTED-SECRET\n",
        "\u00a0x = 1\n",
    ],
)
def test_text_that_is_not_python_is_refused_and_the_error_says_nothing_of_it(
    text: str,
) -> None:
    """The error of the parser quotes the line it stopped at."""
    with pytest.raises(ParseRefused) as caught:
        PYTHON.parse(text)

    shown = "".join(traceback.format_exception(caught.value)) + repr(caught.value)
    assert caught.value.args == ()
    assert "PLANTED" not in shown and "unfinished" not in shown


def test_warning_of_the_parser_about_the_document_is_not_shown() -> None:
    """It quotes the document: `invalid escape sequence '\\d'`. This suite fails on a warning."""
    text = 'pattern = "\\d+"\nother = 1 is 1\n'

    assert subtypes_of(text) == {"pattern": "variable", "other": "variable"}


def test_empty_document_has_only_its_root() -> None:
    assert units_of("") == units_of("")[:1]
    assert subtypes_of("# only a comment\n") == {}


def test_tree_depends_on_the_interpreter_that_parses_the_document() -> None:
    """The grammar is the one of the running Python: a stored tree is of its version."""
    major, minor = sys.version_info[:2]

    assert PYTHON.producer == f"python/1 python{major}.{minor}"
