"""The text of a Python document, addressed as its syntax tree addresses it."""

import ast
import re
from bisect import bisect_right

from ...api import Span

# The syntax tree counts lines as Python does, and columns in bytes of UTF-8.
_LINE_END = re.compile(r"\r\n|\r|\n")
_BLANK = r"(?:[ \t\f]|\\(?:\r\n|\r|\n))"
_NAME_AFTER_KEYWORD = re.compile(
    rf"(?:async{_BLANK}+)?(?:def|class){_BLANK}+([^\s(\[:\\]+)"
)
_BEFORE_A_DECORATOR = " \t\f\r\n\\("


class Source:
    """Turns the positions of a syntax tree into stretches of the text."""

    def __init__(self, text: str) -> None:
        self.text = text
        self._line_starts = [0, *(end.end() for end in _LINE_END.finditer(text))]
        self._is_ascii = text.isascii()

    def span(self, node: ast.stmt | ast.expr) -> Span:
        """Return the stretch a statement or an expression covers."""
        return Span(self._start(node), self.end(node))

    def end(self, node: ast.stmt | ast.expr) -> int:
        # The parser gives an end to every statement and expression it returns.
        assert node.end_lineno is not None and node.end_col_offset is not None  # noqa: S101
        return self._offset(node.end_lineno, node.end_col_offset)

    def start_of_definition(
        self, node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef
    ) -> int:
        """Return where a definition starts: at the `@` of its first decorator, if any."""
        if not node.decorator_list:
            return self._start(node)
        position = self._start(node.decorator_list[0])
        before = position
        while before > 0 and self.text[before - 1] in _BEFORE_A_DECORATOR:
            before -= 1
        sign = before - 1
        # A comment between `@(` and the expression hides the sign: the expression starts it.
        return sign if sign >= 0 and self.text[sign] == "@" else position

    def name_of_definition(
        self, node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef
    ) -> Span:
        """Return where the name of a definition is written, after its keyword."""
        found = _NAME_AFTER_KEYWORD.match(self.text, self._start(node))
        if found is None:
            raise RuntimeError("a definition without a name after its keyword")
        return Span(*found.span(1))

    def line_of(self, offset: int) -> int:
        """Return the line a character is on, counted from 1 as the syntax tree counts it."""
        return bisect_right(self._line_starts, offset)

    def line(self, number: int) -> Span:
        """Return the stretch of a line, without its line end."""
        start = self._line_starts[number - 1]
        if number == len(self._line_starts):
            return Span(start, len(self.text))
        end = self._line_starts[number]
        return Span(start, end - (2 if self.text.startswith("\r\n", end - 2) else 1))

    def starts_with(self, word: str, node: ast.stmt) -> bool:
        return self.text.startswith(word, self._start(node))

    def _start(self, node: ast.stmt | ast.expr) -> int:
        return self._offset(node.lineno, node.col_offset)

    def _offset(self, line: int, column: int) -> int:
        start = self._line_starts[line - 1]
        if self._is_ascii:
            return start + column
        end = (
            self._line_starts[line] if line < len(self._line_starts) else len(self.text)
        )
        in_bytes = self.text[start:end].encode()
        return start + len(in_bytes[:column].decode())
