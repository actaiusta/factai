"""The hidden form of a text that is not a document: what the user wrote to ask."""

from factai.packs import CandidateKind, detect, imitates_prompt_delimiter

from .obscuring import Obscurer, Reserved, numbered


def hidden_form(text: str) -> str:
    """Return a text with its reserved stretches replaced, numbered in it from 1."""
    return Obscurer(text, numbered(detect(text))).document


def hidden_line(line: str) -> str:
    """Return a line as it may be written in a prompt: replaced whole if it imitates a delimiter.

    Joining the lines of a text may write an imitation that none of them held.
    """
    if not imitates_prompt_delimiter(line):
        return line
    return Reserved(0, len(line), CandidateKind.PROMPT_DELIMITER, 1).placeholder
