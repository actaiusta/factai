"""The model chosen for one command on the command line."""

from .errors import Source
from .schema import ModelKeys, model_keys


def read(text: str) -> ModelKeys:
    """Return the provider and the name written as `<provider>:<name>`."""
    # The name may contain colons, as the names of local models do.
    provider, _, name = text.partition(":")
    return model_keys({"provider": provider, "name": name}, Source.COMMAND_LINE)
