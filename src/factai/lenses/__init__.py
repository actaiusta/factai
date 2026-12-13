"""The lenses: what the model is told to look for in the text it is shown."""

from .errors import LensError, LensProblem
from .file import Lens, read_lens
from .included import investigate

__all__ = ["Lens", "LensError", "LensProblem", "investigate", "read_lens"]
