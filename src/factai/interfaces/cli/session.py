"""What a command runs with: the process around it and where it writes."""

from dataclasses import dataclass

from ..surroundings import Surroundings
from .terminal import Terminal


@dataclass(frozen=True)
class Session:
    surroundings: Surroundings
    terminal: Terminal
