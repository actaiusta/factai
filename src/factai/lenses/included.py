"""The lens that comes with factai."""

from importlib import resources

from .file import Lens, read_lens

_FILE = "investigate/LENS.md"


def investigate() -> Lens:
    """Return the lens that answers a question about the corpus."""
    return read_lens(resources.files(__package__).joinpath(_FILE).read_bytes())
