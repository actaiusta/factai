"""What the detection finds in a text."""

from dataclasses import dataclass
from enum import Enum


class CandidateKind(Enum):
    """Why a text is reserved. The order decides between two candidates of equal length."""

    PRIVATE_KEY = "private_key"
    URL_CREDENTIALS = "url_credentials"
    KNOWN_TOKEN = "known_token"  # noqa: S105 - the name of a kind
    SECRET_ASSIGNMENT = "secret_assignment"  # noqa: S105 - the name of a kind
    BASIC_CREDENTIALS = "basic_credentials"
    AUTHORIZATION_CREDENTIALS = "authorization_credentials"
    HIGH_ENTROPY = "high_entropy"
    PROMPT_DELIMITER = "prompt_delimiter"

    @property
    def label(self) -> str:
        """The words that name this kind where the reserved text was."""
        return _LABELS[self]


_LABELS = {
    CandidateKind.PRIVATE_KEY: "private key",
    CandidateKind.URL_CREDENTIALS: "credentials in URL",
    CandidateKind.KNOWN_TOKEN: "known token",
    CandidateKind.SECRET_ASSIGNMENT: "secret value",
    CandidateKind.BASIC_CREDENTIALS: "basic credentials",
    CandidateKind.AUTHORIZATION_CREDENTIALS: "authorization credentials",
    CandidateKind.HIGH_ENTROPY: "high-entropy string",
    CandidateKind.PROMPT_DELIMITER: "prompt delimiter",
}


@dataclass(frozen=True)
class Candidate:
    """A stretch of a text, from ``start`` to ``end`` excluded, counted in characters."""

    start: int
    end: int
    kind: CandidateKind
