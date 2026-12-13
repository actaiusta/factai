"""The control lines of a cited stretch: the lines of its unit that decide whether it runs.

They are the headers of the blocks around the stretch, with the conditions of the
branches tried before its own; for a handler, also the code of its `try`, which raises
or not; and the headers that lead to an exit written before the stretch: a `return`, a
`raise` or an `assert`, or a `continue` or `break` of a loop around it. Only the syntax
decides: a call that never returns is not known as an exit.
"""

import ast
from collections.abc import Iterator, Sequence

from ...api import Controlled, Span
from .source import Source
from .syntax import module_of

_LOOPS = (ast.For, ast.AsyncFor, ast.While)
_DEFINITIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
_EXITS = (ast.Return, ast.Raise)
_LOOP_EXITS = (ast.Continue, ast.Break)
_TRIES = (ast.Try, ast.TryStar)
_OPENING_KEYWORDS = ("else", "elif", "finally")


def control(text: str, asked: Sequence[Controlled]) -> tuple[tuple[Span, ...], ...]:
    """Return the control lines of each cited stretch, in the order of the text."""
    module = module_of(text)
    source = Source(text)
    return tuple(_of(module, source, one) for one in asked)


def _of(module: ast.Module, source: Source, asked: Controlled) -> tuple[Span, ...]:
    first = source.line_of(asked.cited.start)
    last = source.line_of(max(asked.cited.start, asked.cited.end - 1))
    lines = _deciding(module.body, first, source, in_loop=False)
    lines |= _deciding(module.body, last, source, in_loop=False)
    spans = (
        source.line(number) for number in sorted(lines) if not first <= number <= last
    )
    return tuple(
        span
        for span in spans
        if asked.unit.start <= span.start and span.end <= asked.unit.end
    )


def _deciding(
    body: Sequence[ast.stmt], line: int, source: Source, *, in_loop: bool
) -> set[int]:
    """Return the lines that decide whether a line of a body runs."""
    for index, statement in enumerate(body):
        if not statement.lineno <= line <= _end(statement):
            continue
        found: set[int] = set()
        for before in body[:index]:
            found |= _towards_exits(before, source, loop_exits=in_loop)[1]
        for block, opens, headers, loop_body in _blocks(
            statement, source, guarded=True
        ):
            if opens <= line <= _end(block[-1]):
                found |= headers
                # A definition starts a body of its own: its loops are not those around it.
                inside = not isinstance(statement, _DEFINITIONS) and (
                    in_loop or loop_body
                )
                found |= _deciding(block, line, source, in_loop=inside)
        return found
    return set()


def _towards_exits(
    statement: ast.stmt, source: Source, *, loop_exits: bool
) -> tuple[bool, set[int]]:
    """Tell whether a statement holds an exit, with the lines on the way to each.

    ``loop_exits`` says whether a `continue` or a `break` leaves the loop around the
    cited stretch, rather than one inside the statement.
    """
    if isinstance(statement, _EXITS) or (
        loop_exits and isinstance(statement, _LOOP_EXITS)
    ):
        return True, set()
    if isinstance(statement, ast.Assert):
        return True, set(range(statement.lineno, _end(statement) + 1))
    if isinstance(statement, _DEFINITIONS):
        return False, set()
    held, lines = False, set()
    # Only headers lead to an exit: the code a handler guards decides the handler alone.
    for block, _, headers, loop_body in _blocks(statement, source, guarded=False):
        for child in block:
            exits, towards = _towards_exits(
                child, source, loop_exits=loop_exits and not loop_body
            )
            if exits:
                held = True
                lines |= headers | towards
    return held, lines


# A body of a statement: its statements, the line it starts from, its control lines,
# and whether a loop repeats it.
_Block = tuple[list[ast.stmt], int, set[int], bool]


def _blocks(statement: ast.stmt, source: Source, *, guarded: bool) -> Iterator[_Block]:
    """Yield the bodies of a statement.

    A body that follows a keyword, `else`, `except`, `case` or `finally`, starts at that
    keyword; the first body starts after its header. With ``guarded``, the control
    lines of a handler hold the code of its `try`.
    """
    if isinstance(statement, ast.If):
        test = _header(source, statement.lineno, statement.body)
        yield statement.body, _after(test, statement.body), test, False
        if statement.orelse:
            opened = _keyword(source, statement.body, statement.orelse)
            yield statement.orelse, _at(opened, statement.orelse), test | opened, False
    elif isinstance(statement, _LOOPS):
        header = _header(source, statement.lineno, statement.body)
        yield statement.body, _after(header, statement.body), header, True
        if statement.orelse:
            opened = _keyword(source, statement.body, statement.orelse)
            yield (
                statement.orelse,
                _at(opened, statement.orelse),
                header | opened,
                False,
            )
    elif isinstance(statement, (ast.With, ast.AsyncWith)):
        header = _header(source, statement.lineno, statement.body)
        yield statement.body, _after(header, statement.body), header, False
    elif isinstance(statement, _TRIES):
        yield from _try_blocks(statement, source, guarded=guarded)
    elif isinstance(statement, ast.Match):
        first_case = statement.cases[0].pattern.lineno
        header = _header(source, statement.lineno, [], until=first_case)
        for case in statement.cases:
            header = header | _header(source, case.pattern.lineno, case.body)
            yield case.body, case.pattern.lineno, header, False
    elif isinstance(statement, _DEFINITIONS):
        yield statement.body, statement.lineno, set(), False


def _try_blocks(
    statement: ast.Try | ast.TryStar, source: Source, *, guarded: bool
) -> Iterator[_Block]:
    opened = _header(source, statement.lineno, statement.body)
    yield statement.body, _after(opened, statement.body), opened, False
    # A handler runs when the code of its `try` raises: that code decides it.
    handled = opened | (_written(source, statement.body) if guarded else set())
    for handler in statement.handlers:
        handled = handled | _header(source, handler.lineno, handler.body)
        yield handler.body, handler.lineno, handled, False
    before = statement.handlers[-1].body if statement.handlers else statement.body
    if statement.orelse:
        opened_else = _keyword(source, before, statement.orelse)
        yield (
            statement.orelse,
            _at(opened_else, statement.orelse),
            opened | opened_else,
            False,
        )
        before = statement.orelse
    if statement.finalbody:
        closing = _keyword(source, before, statement.finalbody)
        yield (
            statement.finalbody,
            _at(closing, statement.finalbody),
            opened | closing,
            False,
        )


def _after(header: set[int], block: list[ast.stmt]) -> int:
    """Return where a first body starts: after its header, or where its first statement is."""
    # A comment above its first statement is in the body.
    return min(max(header) + 1, block[0].lineno)


def _at(keyword: set[int], block: list[ast.stmt]) -> int:
    """Return where a body that follows a keyword starts: at the keyword."""
    return min(keyword, default=block[0].lineno)


def _written(source: Source, block: list[ast.stmt]) -> set[int]:
    """Return the lines of a block that hold code."""
    return _code(source, block[0].lineno, _end(block[-1]) + 1)


def _code(source: Source, first: int, end: int) -> set[int]:
    """Return the lines from ``first`` to ``end`` excluded that are not blank or only a comment."""
    lines = set()
    for number in range(first, end):
        span = source.line(number)
        words = source.text[span.start : span.end].strip()
        if words and not words.startswith("#"):
            lines.add(number)
    return lines


def _header(
    source: Source, first: int, block: list[ast.stmt], until: int | None = None
) -> set[int]:
    """Return the lines of a header: from its keyword to the line before its block.

    Blank lines and comments between them are not part of it.
    """
    end = until if until is not None else block[0].lineno
    lines = {first} | _code(source, first + 1, end)
    if (
        until is None
        and source.text[source.line(end).start : source.span(block[0]).start].strip()
    ):
        # The block starts on the line that closes the header: `if (a\n and b): act()`.
        lines.add(end)
    return lines


def _keyword(source: Source, before: list[ast.stmt], after: list[ast.stmt]) -> set[int]:
    """Return the line of the keyword that opens a block: `else`, `elif` or `finally`.

    The syntax tree does not place it: it is the last line, between the two blocks,
    that starts with one of them.
    """
    found: set[int] = set()
    for number in range(_end(before[-1]) + 1, after[0].lineno + 1):
        span = source.line(number)
        words = source.text[span.start : span.end].lstrip()
        if words and words.split(None, 1)[0].split(":", 1)[0] in _OPENING_KEYWORDS:
            found = {number}
    return found


def _end(node: ast.AST) -> int:
    # The parser gives an end to every statement and expression it returns.
    end = getattr(node, "end_lineno", None)
    return end if isinstance(end, int) else getattr(node, "lineno", 0)
