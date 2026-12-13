"""The identity of a finding: the fact and the texts it is anchored to, wherever they move."""

from collections.abc import Sequence

from factai.corpus import derived_identifier, text_fingerprint

from .model import SOURCE, Anchor
from .text import normalised_quote, normalised_statement

_PREFIX = "F-"


def finding_id(statement: str, anchors: Sequence[Anchor]) -> str:
    """Return the identifier of the finding a statement with its anchors is.

    Lines and positions are left out: if the text moves, the fact is the same. So
    is the consequence, which no anchor verifies.
    """
    cited = {cited_as(anchor) for anchor in anchors}
    return derived_identifier(
        _PREFIX,
        {
            "statement": normalised_statement(statement),
            "anchors": [list(one) for one in sorted(cited)],
            "evidence": [],
        },
    )


def cited_as(anchor: Anchor) -> tuple[str, str, str]:
    """Return what of an anchor the identity of its finding holds."""
    return SOURCE, anchor.unit, text_fingerprint(normalised_quote(anchor.text))
