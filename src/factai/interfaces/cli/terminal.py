"""Where the command line writes: results on standard output, the rest on standard error."""

import contextlib
import io
import os
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, TextIO

from factai.view.console import Line, Piece, Style, plain

if TYPE_CHECKING:
    from rich.console import Console

# The colours of factai. Nothing else gives a colour: a piece's text is never read
# for markup, emoji or patterns to highlight.
_PALETTE = {
    Style.LABEL: "bold",
    Style.NAME: "cyan",
    Style.PLACE: "green",
    Style.KEYWORD: "magenta",
    Style.WARNING: "yellow",
    Style.PROBLEM: "bold red",
    Style.QUIET: "dim",
}


@dataclass(frozen=True)
class Streams:
    out: TextIO
    err: TextIO
    # Where a person answers a question; None where no one can.
    in_: TextIO | None = None


class Terminal:
    """Writes lines with colours to a terminal, and as plain text to a file or a pipe."""

    def __init__(self, streams: Streams, environment: Mapping[str, str]) -> None:
        self.streams = streams
        self._environment = environment
        self._consoles: dict[int, Console] = {}
        # The reader closed the pipe: the rest of the output has nowhere to go.
        self.closed = False

    def lines(self, lines: Iterable[Line]) -> None:
        self._write(self.streams.out, tuple(lines))

    def text(self, text: str) -> None:
        """Write text already made of printable characters, as JSON is."""
        self._emit(self.streams.out, lambda: self.streams.out.write(text))

    def note(self, lines: Iterable[Line]) -> None:
        self._write(self.streams.err, tuple(lines))

    def message(self, first: str, *rest: str) -> None:
        """Write what went wrong and what to do, on standard error."""
        lines: list[Line] = [(Piece("factai", Style.PROBLEM), Piece(f": {first}"))]
        lines.extend((Piece(line),) for line in rest)
        self._write(self.streams.err, tuple(lines))

    def can_ask(self) -> bool:
        """Tell whether a person at a terminal can answer a question."""
        answers = self.streams.in_
        return answers is not None and answers.isatty()

    def ask(self, question: str) -> str:
        """Write the question on standard error and return the line answered, without its end.

        The question is factai's own text, written as it is.
        """
        err = self.streams.err
        self._emit(err, lambda: err.write(question))
        answers = self.streams.in_
        if answers is None:
            return ""
        return answers.readline().rstrip("\r\n")

    def _write(self, stream: TextIO, lines: tuple[Line, ...]) -> None:
        if not self._coloured(stream):
            self._emit(stream, lambda: stream.write(plain(lines)))
            return
        from rich.text import Text

        console = self._console(stream)
        coloured = Text("\n").join(
            Text.assemble(
                *(
                    (piece.text, _PALETTE[piece.style] if piece.style else "")
                    for piece in line
                )
            )
            for line in lines
        )
        self._emit(stream, lambda: console.print(coloured))

    def coloured_out(self) -> bool:
        """Tell whether what goes to standard output may have colours."""
        return self._coloured(self.streams.out)

    def _coloured(self, stream: TextIO) -> bool:
        return stream.isatty() and self._environment.get("TERM") != "dumb"

    def _console(self, stream: TextIO) -> "Console":
        # Imported only for a terminal: a pipe or a file never waits for it.
        from rich.console import Console

        if id(stream) not in self._consoles:
            self._consoles[id(stream)] = Console(
                file=stream,
                force_terminal=True,
                markup=False,
                emoji=False,
                highlight=False,
                soft_wrap=True,
                _environ=dict(self._environment),
            )
        return self._consoles[id(stream)]

    def _emit(self, stream: TextIO, write: Callable[[], object]) -> None:
        """Write, unless the reader of the results has gone: then the rest is dropped.

        The command still ends with its own code: what it did is done.
        """
        if stream is self.streams.out and self.closed:
            return
        try:
            write()
            stream.flush()
        except BrokenPipeError:
            if stream is not self.streams.out:
                raise
            self.closed = True
            _drop_the_rest(stream)


def _drop_the_rest(stream: TextIO) -> None:
    """Point the stream at nothing, so that the text still buffered goes nowhere at exit."""
    with contextlib.suppress(AttributeError, OSError, io.UnsupportedOperation):
        nothing = os.open(os.devnull, os.O_WRONLY)
        os.dup2(nothing, stream.fileno())
        os.close(nothing)
