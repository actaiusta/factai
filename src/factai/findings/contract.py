"""The response contract: the text that tells the model how to read and how to reply."""

from importlib import resources

# Enters the identity of an observation: after the first release, a change of the text
# is a new version.
VERSION = 1
_FILE = "response_contract.txt"


def text() -> str:
    """Return the text of the contract, as it opens the system message."""
    written = resources.files(__package__).joinpath(_FILE).read_text(encoding="utf-8")
    # The line end that closes the file is not part of the contract.
    return written.removesuffix("\n")


def schema() -> str:
    """Return the schema of the reply: the last line of the contract."""
    return text().rpartition("\n")[2]
